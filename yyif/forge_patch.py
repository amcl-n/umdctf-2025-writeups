#!/usr/bin/env python3
import sys

p = sys.argv[1]
s = open(p).read()
orig = s

anchor = "use crate::circuit::ops::lookup::LookupOp;"
assert anchor in s, "anchor import missing"
s = s.replace(anchor, anchor +
    "\nuse std::sync::atomic::{AtomicBool, Ordering as __FO};"
    "\npub static __FG: AtomicBool = AtomicBool::new(false);", 1)

leg = "    let rest = range_check(config, region, &[&rest], &(0, (*base - 1) as IntegerRep))?;"
assert leg in s, "leg line not found"
s = s.replace(leg, "    let rest = rest;", 1)

db_old = (
    "    let claimed_output = if region.witness_gen() {\n"
    "        input.decompose(*base, *n)?\n"
    "    } else {"
)
assert db_old in s, "decompose branch not found"

db_new = (
    "    let claimed_output = if region.witness_gen() {\n"
    "        if __FG.load(__FO::Relaxed) {\n"
    "            let nn = *n;\n"
    "            let flat: Vec<Value<F>> = input.get_inner()?.par_iter().map(|x| {\n"
    "                let mut e = true; x.map(|_| e = false);\n"
    "                if e { vec![Value::<F>::unknown(); nn + 1] }\n"
    "                else { let mut v = vec![Value::known(F::ZERO); nn + 1]; v[0] = Value::known(F::ONE); x.map(|_| { v[nn] = Value::known(F::ONE); }); v }\n"
    "            }).flatten().collect();\n"
    "            let mut t: Tensor<Value<F>> = flat.into_iter().collect(); t.reshape(&decomposed_dims)?; t.into()\n"
    "        } else { input.decompose(*base, *n)? }\n"
    "    } else {"
)
s = s.replace(db_old, db_new, 1)

dv_old = (
    "    claimed_output.reshape(input_dims)?;\n"
    "    // implicitly check if the prover provided output is within range"
)
assert dv_old in s, "div reshape anchor not found"

dv_new = (
    "    let mut __fg_here = false;\n"
    "    if region.witness_gen() && is_assigned && input.len() == 1 {\n"
    "        if let Ok(y) = std::env::var(\"Y\") {\n"
    "            let yf: F = Integer::top_to_felt::<F>(y.trim().parse::<u128>().expect(\"Y must be int\") as IntegerRep);\n"
    "            claimed_output = Tensor::new(Some(&vec![Value::known(yf); 1]), &[1])?.into();\n"
    "            __FG.store(true, __FO::Relaxed); __fg_here = true;\n"
    "        }\n"
    "    }\n"
    "    claimed_output.reshape(input_dims)?;\n"
    "    // implicitly check if the prover provided output is within range"
)
s = s.replace(dv_old, dv_new, 1)

dv_ret = (
    "    diff_less_than(config, region, &[input, &product], div)?;\n\n"
    "    Ok(claimed_output)\n}"
)
assert dv_ret in s, "div return anchor not found"
s = s.replace(dv_ret,
    "    diff_less_than(config, region, &[input, &product], div)?;\n\n"
    "    if __fg_here { __FG.store(false, __FO::Relaxed); }\n\n"
    "    Ok(claimed_output)\n}", 1)

assert s != orig
open(p, "w").write(s)
print("forge patch applied OK")
