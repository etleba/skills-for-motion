#!/usr/bin/env python3
"""Search bounded simulation parameters by grid, random, Latin-hypercube, coordinate, evolutionary or
Gaussian-process expected-improvement (bayesian) strategies.

Each candidate is evaluated by either a local polynomial response model or a caller-supplied
simulator command. A command objective runs the given argv (no shell) once per new candidate,
sends {"parameters": {...}, "evaluation_index": n} as JSON on stdin and reads one JSON object from
stdout: {"loss": number} plus optional "feasible": false and any extra metrics. Crashes, timeouts,
non-JSON output and feasible=false are recorded as infeasible candidates, never as low losses.
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import random
import subprocess
from pathlib import Path

from _safe_output import emit_json_text

MODES = ("grid", "random", "latin-hypercube", "coordinate", "evolutionary", "bayesian")


def finite(value,label):
    try: number=float(value)
    except (TypeError,ValueError) as exc: raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(number): raise ValueError(f"{label} must be finite")
    return number


def integer(value,label,minimum=1):
    number=finite(value,label)
    if not number.is_integer() or number<minimum: raise ValueError(f"{label} must be an integer >= {minimum}")
    return int(number)


def parse_parameters(raw):
    if not isinstance(raw,dict) or not raw: raise ValueError("parameters must be a non-empty object")
    rows={}
    for name,spec in raw.items():
        if not isinstance(spec,dict): raise ValueError(f"parameter {name} must be an object")
        low=finite(spec.get("min"),f"{name}.min"); high=finite(spec.get("max"),f"{name}.max")
        if high<low: raise ValueError(f"{name}.max must be >= min")
        initial=finite(spec.get("initial",(low+high)/2),f"{name}.initial")
        if not low<=initial<=high: raise ValueError(f"{name}.initial outside bounds")
        rows[str(name)]={"min":low,"max":high,"initial":initial,"steps":integer(spec.get("steps",11),f"{name}.steps",2)}
    return rows


def polynomial_response(model,params):
    if not isinstance(model,dict): raise ValueError("response_model must be an object")
    value=finite(model.get("bias",0),"response_model.bias")
    for name,coefficient in model.get("linear",{}).items():
        if name not in params: raise ValueError(f"unknown linear parameter {name}")
        value+=finite(coefficient,f"linear.{name}")*params[name]
    for name,coefficient in model.get("quadratic",{}).items():
        if name not in params: raise ValueError(f"unknown quadratic parameter {name}")
        value+=finite(coefficient,f"quadratic.{name}")*params[name]*params[name]
    cross_terms=model.get("cross",[])
    if not isinstance(cross_terms,list): raise ValueError("response_model.cross must be an array")
    for index,term in enumerate(cross_terms):
        if not isinstance(term,dict) or term.get("a") not in params or term.get("b") not in params:
            raise ValueError(f"cross[{index}] has unknown parameters")
        value+=finite(term.get("coefficient"),f"cross[{index}].coefficient")*params[term["a"]]*params[term["b"]]
    return value


class BudgetExhausted(Exception):
    pass


class Evaluator:
    """Counts real evaluations, enforces the budget and reuses results for repeated candidates."""

    def __init__(self, objective, max_evaluations):
        self.kind = objective["type"]
        self.objective = objective
        self.max_evaluations = max_evaluations
        self.count = 0
        self.cache = {}
        self.rows = []

    def key(self, params):
        return tuple(sorted((name, float(f"{value:.12g}")) for name, value in params.items()))

    def __call__(self, params):
        key = self.key(params)
        if key in self.cache:
            return self.cache[key]
        if self.count >= self.max_evaluations:
            raise BudgetExhausted()
        self.count += 1
        row = self.polynomial(params) if self.kind == "polynomial" else self.command(params)
        row["evaluation_index"] = self.count
        self.cache[key] = row
        self.rows.append(row)
        return row

    def polynomial(self, params):
        prediction = polynomial_response(self.objective["response_model"], params)
        return {"parameters": dict(params), "prediction": prediction,
                "loss": (prediction - self.objective["target"]) ** 2, "feasible": True}

    def command(self, params):
        payload = json.dumps({"parameters": params, "evaluation_index": self.count})
        base = {"parameters": dict(params), "loss": None, "feasible": False}
        try:
            done = subprocess.run(self.objective["argv"], input=payload, capture_output=True, text=True,
                                  timeout=self.objective["timeout_s"], cwd=self.objective.get("cwd"))
        except subprocess.TimeoutExpired:
            return {**base, "error": f"timed out after {self.objective['timeout_s']} s"}
        except OSError as exc:
            raise ValueError(f"objective command could not start: {exc}") from exc
        if done.returncode != 0:
            return {**base, "error": f"exit {done.returncode}: {done.stderr.strip()[-300:]}"}
        try:
            reply = json.loads(done.stdout)
        except json.JSONDecodeError:
            return {**base, "error": "stdout was not one JSON object"}
        if not isinstance(reply, dict):
            return {**base, "error": "stdout JSON must be an object"}
        metrics = {k: v for k, v in reply.items() if k not in ("loss", "feasible")}
        if reply.get("feasible", True) is False:
            return {**base, "metrics": metrics, "error": "reported infeasible"}
        try:
            loss = finite(reply.get("loss"), "loss")
        except ValueError:
            return {**base, "metrics": metrics, "error": "missing or non-finite loss"}
        return {"parameters": dict(params), "loss": loss, "feasible": True, "metrics": metrics}


def parse_objective(spec):
    objective = spec.get("objective")
    if objective is None:
        objective = {"type": "polynomial", "response_model": spec.get("response_model"), "target": spec.get("target")}
    if not isinstance(objective, dict):
        raise ValueError("objective must be an object")
    kind = str(objective.get("type", "polynomial"))
    if kind == "polynomial":
        return {"type": "polynomial", "response_model": objective.get("response_model"),
                "target": finite(objective.get("target"), "target")}
    if kind == "command":
        argv = objective.get("argv")
        if not isinstance(argv, list) or not argv or any(not isinstance(x, str) or not x for x in argv):
            raise ValueError("objective.argv must be a non-empty array of strings")
        timeout = finite(objective.get("timeout_s", 600), "objective.timeout_s")
        if timeout <= 0:
            raise ValueError("objective.timeout_s must be positive")
        cwd = objective.get("cwd")
        if cwd is not None and not Path(str(cwd)).is_dir():
            raise ValueError("objective.cwd must be an existing directory")
        return {"type": "command", "argv": argv, "timeout_s": timeout, "cwd": None if cwd is None else str(cwd)}
    raise ValueError("objective.type must be polynomial or command")


def loss_of(row):
    return row["loss"] if row.get("feasible") else math.inf


def keep_top(rows,count=10):
    feasible=[row for row in rows if row.get("feasible")]
    return sorted(feasible,key=lambda row:(row["loss"],tuple(sorted(row["parameters"].items()))))[:count]


def grid_search(parameters,evaluate,max_evaluations):
    names=list(parameters); grids=[]; total=1
    for name in names:
        row=parameters[name]; values=[row["min"]+(row["max"]-row["min"])*i/(row["steps"]-1) for i in range(row["steps"])]
        grids.append(values); total*=len(values)
    if total>max_evaluations: raise ValueError(f"grid requires {total} evaluations, above max_evaluations={max_evaluations}")
    for values in itertools.product(*grids):
        evaluate(dict(zip(names,values)))


def random_search(parameters,evaluate,count,rng):
    for _ in range(count):
        evaluate({name:rng.uniform(spec["min"],spec["max"]) for name,spec in parameters.items()})


def lhs_points(parameters,count,rng):
    names=list(parameters); columns={}
    for name,spec in parameters.items():
        permutation=list(range(count)); rng.shuffle(permutation)
        span=spec["max"]-spec["min"]
        columns[name]=[spec["min"]+span*(permutation[i]+rng.random())/count for i in range(count)]
    return [{name:columns[name][i] for name in names} for i in range(count)]


def lhs_search(parameters,evaluate,count,rng):
    for point in lhs_points(parameters,count,rng):
        evaluate(point)


def coordinate_search(parameters,evaluate,passes,step_fraction):
    current={name:spec["initial"] for name,spec in parameters.items()}
    current_row=evaluate(current)
    step={name:(spec["max"]-spec["min"])*step_fraction for name,spec in parameters.items()}
    for _ in range(passes):
        changed=False
        for name,spec in parameters.items():
            for direction in (-1,1):
                proposal=dict(current); proposal[name]=max(spec["min"],min(spec["max"],current[name]+direction*step[name]))
                row=evaluate(proposal)
                if loss_of(row)+1e-15<loss_of(current_row):
                    current,current_row,changed=dict(proposal),row,True
        if not changed:
            step={name:value*0.5 for name,value in step.items()}


def evolutionary_search(parameters,evaluate,population,generations,mutation_fraction,rng):
    pop=[{name:rng.uniform(spec["min"],spec["max"]) for name,spec in parameters.items()} for _ in range(population)]
    for _ in range(generations):
        scored=[evaluate(candidate) for candidate in pop]
        ranked=sorted(scored,key=lambda row:(loss_of(row),tuple(sorted(row["parameters"].items()))))
        parents=[row["parameters"] for row in ranked[:max(2,population//4)]]
        next_pop=[dict(parent) for parent in parents]
        while len(next_pop)<population:
            a,b=rng.choice(parents),rng.choice(parents); child={}
            for name,spec in parameters.items():
                base=a[name] if rng.random()<0.5 else b[name]
                sigma=(spec["max"]-spec["min"])*mutation_fraction
                child[name]=max(spec["min"],min(spec["max"],base+rng.gauss(0,sigma)))
            next_pop.append(child)
        pop=next_pop[:population]


# Gaussian-process surrogate with expected improvement, in pure Python for portability.

def kernel(a, b, scale):
    return math.exp(-0.5 * sum((x - y) ** 2 for x, y in zip(a, b)) / (scale * scale))


def cholesky(matrix):
    n = len(matrix)
    lower = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            total = matrix[i][j] - sum(lower[i][k] * lower[j][k] for k in range(j))
            if i == j:
                if total <= 0:
                    raise ValueError("kernel matrix is not positive definite")
                lower[i][j] = math.sqrt(total)
            else:
                lower[i][j] = total / lower[j][j]
    return lower


def forward(lower, vector):
    out = []
    for i, value in enumerate(vector):
        out.append((value - sum(lower[i][k] * out[k] for k in range(i))) / lower[i][i])
    return out


def backward(lower, vector):
    n = len(vector)
    out = [0.0] * n
    for i in range(n - 1, -1, -1):
        out[i] = (vector[i] - sum(lower[k][i] * out[k] for k in range(i + 1, n))) / lower[i][i]
    return out


def fit_gp(points, values, scale, noise):
    n = len(points)
    matrix = [[kernel(points[i], points[j], scale) + (noise if i == j else 0.0) for j in range(n)] for i in range(n)]
    lower = cholesky(matrix)
    alpha = backward(lower, forward(lower, values))
    log_likelihood = (-0.5 * sum(v * a for v, a in zip(values, alpha))
                      - sum(math.log(lower[i][i]) for i in range(n)) - 0.5 * n * math.log(2 * math.pi))
    return {"points": points, "lower": lower, "alpha": alpha, "scale": scale, "noise": noise,
            "log_likelihood": log_likelihood}


def predict(model, point):
    k_star = [kernel(point, p, model["scale"]) for p in model["points"]]
    mean = sum(k * a for k, a in zip(k_star, model["alpha"]))
    v = forward(model["lower"], k_star)
    variance = max(1e-12, 1.0 + model["noise"] - sum(x * x for x in v))
    return mean, math.sqrt(variance)


def expected_improvement(mean, sd, best, xi):
    improvement = best - mean - xi
    z = improvement / sd
    cdf = 0.5 * (1 + math.erf(z / math.sqrt(2)))
    pdf = math.exp(-0.5 * z * z) / math.sqrt(2 * math.pi)
    return improvement * cdf + sd * pdf


def bayesian_search(parameters, evaluate, rng, initial, iterations, pool, xi, noise, history, transform="auto"):
    names = list(parameters)
    if any(parameters[n]["max"] <= parameters[n]["min"] for n in names):
        raise ValueError("bayesian search needs max > min for every parameter")
    def to_unit(params):
        return [(params[n] - parameters[n]["min"]) / (parameters[n]["max"] - parameters[n]["min"]) for n in names]
    def from_unit(u):
        return {n: parameters[n]["min"] + min(1.0, max(0.0, x)) * (parameters[n]["max"] - parameters[n]["min"])
                for n, x in zip(names, u)}
    for point in lhs_points(parameters, initial, rng):
        evaluate(point)
    unit_lhs = {n: {"min": 0.0, "max": 1.0} for n in names}
    for iteration in range(iterations):
        rows = evaluate.rows
        feasible = [row for row in rows if row["feasible"]]
        if len(feasible) < 2:
            evaluate(lhs_points(parameters, 1, rng)[0])
            history.append({"iteration": iteration + 1, "action": "space-filling sample (fewer than two feasible results)"})
            continue
        xs = [to_unit(row["parameters"]) for row in feasible]
        ys = [row["loss"] for row in feasible]
        # Losses spanning orders of magnitude flatten the bottom of the bowl in standardised units;
        # modelling log-loss keeps the surrogate able to resolve improvement near the incumbent.
        use_log = transform == "log" or (transform == "auto" and min(ys) >= 0)
        if use_log:
            if min(ys) < 0:
                raise ValueError("loss_transform log requires non-negative losses")
            floor = max(1e-300, 1e-12 * max(ys))
            ys = [math.log(y + floor) for y in ys]
        mu = sum(ys) / len(ys)
        sd = math.sqrt(sum((y - mu) ** 2 for y in ys) / len(ys)) or 1.0
        z = [(y - mu) / sd for y in ys]
        model = None
        for scale in (0.05, 0.1, 0.2, 0.3, 0.5, 0.8, 1.2):
            try:
                candidate = fit_gp(xs, z, scale, noise)
            except ValueError:
                continue
            if model is None or candidate["log_likelihood"] > model["log_likelihood"]:
                model = candidate
        if model is None:
            raise ValueError("surrogate fit failed; increase noise")
        infeasible = [to_unit(row["parameters"]) for row in rows if not row["feasible"]]
        everything = xs + infeasible
        best_index = min(range(len(z)), key=lambda i: z[i])
        candidates = [[pt[n] for n in names] for pt in lhs_points(unit_lhs, pool, rng)]
        for sigma in (0.2, 0.05, 0.01):
            candidates += [[min(1.0, max(0.0, x + rng.gauss(0, sigma))) for x in xs[best_index]] for _ in range(16)]
        chosen = None
        for u in candidates:
            if min(sum((a - b) ** 2 for a, b in zip(u, p)) for p in everything) < 1e-12:
                continue
            mean, spread = predict(model, u)
            score = expected_improvement(mean, spread, z[best_index], xi)
            if infeasible:
                good = sum(kernel(u, p, model["scale"]) for p in xs)
                bad = sum(kernel(u, p, model["scale"]) for p in infeasible)
                score *= (good + 0.5) / (good + bad + 1.0)
            if chosen is None or score > chosen[0]:
                chosen = (score, u, mean, spread)
        if chosen is None:
            break
        row = evaluate(from_unit(chosen[1]))
        predicted = mu + sd * chosen[2]
        history.append({"iteration": iteration + 1, "length_scale": model["scale"],
                        "modelled_quantity": "log(loss)" if use_log else "loss",
                        "acquisition": chosen[0], "predicted": predicted,
                        "predicted_sd": sd * chosen[3], "observed_loss": row["loss"],
                        "feasible": row["feasible"]})


def run(spec):
    parameters=parse_parameters(spec.get("parameters")); objective=parse_objective(spec)
    mode=str(spec.get("mode","grid"))
    if mode not in MODES: raise ValueError(f"mode must be one of {', '.join(MODES)}")
    max_evaluations=integer(spec.get("max_evaluations",100000 if objective["type"]=="polynomial" else 200),"max_evaluations")
    seed=integer(spec.get("seed",0),"seed",0); rng=random.Random(seed)
    evaluate=Evaluator(objective,max_evaluations); history=[]; exhausted=False
    try:
        if mode=="grid": grid_search(parameters,evaluate,max_evaluations)
        elif mode=="random": random_search(parameters,evaluate,integer(spec.get("evaluations",100),"evaluations"),rng)
        elif mode=="latin-hypercube": lhs_search(parameters,evaluate,integer(spec.get("evaluations",100),"evaluations"),rng)
        elif mode=="coordinate":
            fraction=finite(spec.get("step_fraction",0.25),"step_fraction")
            if not 0<fraction<=1: raise ValueError("step_fraction must be in (0,1]")
            coordinate_search(parameters,evaluate,integer(spec.get("passes",10),"passes"),fraction)
        elif mode=="evolutionary":
            mutation=finite(spec.get("mutation_fraction",0.1),"mutation_fraction")
            if mutation<0: raise ValueError("mutation_fraction must be non-negative")
            population=integer(spec.get("population",20),"population",4); generations=integer(spec.get("generations",10),"generations")
            evolutionary_search(parameters,evaluate,population,generations,mutation,rng)
        else:
            dims=len(parameters)
            initial=integer(spec.get("initial_samples",max(5,2*dims+1)),"initial_samples",2)
            iterations=integer(spec.get("iterations",20),"iterations",1)
            pool=integer(spec.get("candidate_pool",256),"candidate_pool",8)
            xi=finite(spec.get("exploration",0.01),"exploration"); noise=finite(spec.get("noise",1e-6),"noise")
            if xi<0 or noise<=0: raise ValueError("exploration must be non-negative and noise positive")
            if initial+iterations>200: raise ValueError("bayesian search is limited to 200 evaluations in this pure-Python surrogate")
            transform=str(spec.get("loss_transform","auto"))
            if transform not in {"auto","log","none"}: raise ValueError("loss_transform must be auto, log or none")
            bayesian_search(parameters,evaluate,rng,initial,iterations,pool,xi,noise,history,transform)
    except BudgetExhausted:
        exhausted=True
    rows=evaluate.rows
    top=keep_top(rows); infeasible=[row for row in rows if not row["feasible"]]
    result={"mode":mode,"seed":seed,"objective_type":objective["type"],"evaluations":evaluate.count,
            "max_evaluations":max_evaluations,"budget_exhausted":exhausted,
            "feasible_evaluations":len(rows)-len(infeasible),"infeasible_evaluations":len(infeasible),
            "best":top[0] if top else None,"top_candidates":top,"infeasible_samples":infeasible[:20],
            "status":"PASS" if top else "FAIL",
            "interpretation_boundary":"Search results describe only the evaluated candidates under the declared objective. None of these strategies proves a global optimum; a polynomial objective is a local stand-in, and a command objective is only as meaningful as the simulator and loss it runs. Validate the chosen parameters on held-out conditions and inspect the motion itself."}
    if objective["type"]=="polynomial": result["target"]=objective["target"]
    if mode=="bayesian": result["surrogate_history"]=history
    return result


def self_test():
    import sys
    base={"parameters":{"x":{"min":0,"max":2,"steps":21,"initial":0}},
          "response_model":{"linear":{"x":2}},"target":2,"seed":4}
    grid=run({**base,"mode":"grid"}); assert abs(grid["best"]["parameters"]["x"]-1)<1e-12
    lhs=run({**base,"mode":"latin-hypercube","evaluations":40}); assert lhs["evaluations"]==40
    coordinate=run({**base,"mode":"coordinate","passes":8,"step_fraction":0.5}); assert coordinate["best"]["loss"]<1e-8
    evolutionary=run({**base,"mode":"evolutionary","population":10,"generations":5,"mutation_fraction":0.1})
    assert evolutionary["evaluations"]<=50 and evolutionary["best"]["loss"]<1e-2
    capped=run({**base,"mode":"random","evaluations":50,"max_evaluations":10})
    assert capped["budget_exhausted"] and capped["evaluations"]==10
    bowl={"parameters":{"x":{"min":-1,"max":1},"y":{"min":-1,"max":1}},
          "objective":{"type":"polynomial","target":0,"response_model":{"bias":0.13,"linear":{"x":-0.6,"y":0.4},
                                                                      "quadratic":{"x":1,"y":1}}},
          "mode":"bayesian","seed":3,"initial_samples":6,"iterations":20}
    bayes=run(bowl)
    assert bayes["evaluations"]==26 and bayes["best"]["loss"]<1e-5, bayes["best"]
    # An infeasible (crashing) region must steer the surrogate away, not register as a low loss.
    walled={**bowl,"objective":{"type":"command","argv":[sys.executable,"-c",
            "import json,sys;p=json.load(sys.stdin)['parameters'];x,y=p['x'],p['y'];"
            "print(json.dumps({'feasible':False} if x<-0.3 else {'loss':((x-0.3)**2+(y+0.2)**2)**2}))"],
            "timeout_s":60},"iterations":12}
    guarded=run(walled)
    assert guarded["best"]["parameters"]["x"]>=-0.3 and all(not r["feasible"] for r in guarded["infeasible_samples"])
    code=("import json,sys;p=json.load(sys.stdin)['parameters'];x=p['x'];"
          "print(json.dumps({'feasible':False} if x>0.95 else {'loss':(x-0.7)**2,'peak':x}))")
    sim={"parameters":{"x":{"min":0,"max":1,"steps":11}},"mode":"grid",
         "objective":{"type":"command","argv":[sys.executable,"-c",code],"timeout_s":60}}
    commanded=run(sim)
    assert abs(commanded["best"]["parameters"]["x"]-0.7)<1e-12 and commanded["infeasible_evaluations"]==1
    assert commanded["best"]["metrics"]["peak"]==commanded["best"]["parameters"]["x"]
    return {"status":"PASS","grid_x":grid["best"]["parameters"]["x"],"bayesian_best_loss":bayes["best"]["loss"],
            "command_infeasible":commanded["infeasible_evaluations"]}


def main():
    parser=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input",nargs="?",help="JSON bounded-search specification")
    parser.add_argument("--output",help="JSON result path; refuses to replace an existing file unless --force")
    parser.add_argument("--force",action="store_true",help="replace an existing output file")
    parser.add_argument("--self-test",action="store_true")
    args=parser.parse_args(); result=self_test() if args.self_test else run(json.loads(Path(args.input).read_text(encoding="utf-8"))) if args.input else parser.error("input required unless --self-test")
    emit_json_text(json.dumps(result,indent=2,sort_keys=True)+"\n",args.output,args.input,args.force)
    return 1 if result.get("status")=="FAIL" else 0


if __name__=="__main__": raise SystemExit(main())
