from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from GO.critic import CriticDiagnosis, CriticPromptView, FailureMode, stable_verifier_source_id
from GO.mutation import EvaluationArtifactRef, MutationPipeline, MutationStatus, VerifierArtifact
from GO.mutation.bundle_loader import load_evidence_bundle
from GO.refiner import validate_generated_verifier


ROOT=Path(__file__).resolve().parents[2]
ROOT_SOURCE=(ROOT/"GO/verifiers/root/verifier.py").read_text()
ROOT_ID="sha256:9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311"
BUNDLE_PATH=ROOT/"GO/outputs/critics/root_collapse_fixture_qwen3_8b_critic_v1/input_bundle.json"
CHILD_SOURCE=(ROOT/"GO/outputs/refiners/root_collapse_structured_refiner_attempt_3/candidate_verifier.py").read_text()
CHILD_ID="sha256:9af66c74bca14c4d595853981c321dfc6e216e505201b98ee0d1e06a9ae26d11"


def parent(): return VerifierArtifact(ROOT_ID,ROOT_SOURCE,"GO/verifiers/root/verifier.py",None,"trusted_root","not_required",{"role":"permissive_root"})
def ref(name="eval",split="train",eligible=True): return EvaluationArtifactRef(name,str(BUNDLE_PATH.parent),split,eligible,"resource_collapse",12,True,str(BUNDLE_PATH))


def diagnosis():
    d=json.loads((BUNDLE_PATH.parent/"diagnosis.json").read_text())
    return CriticDiagnosis(d["schema_version"],d["input_bundle_hash"],d["verifier_id"],d["overall_assessment"],
        tuple(FailureMode(m["category"],m["severity"],m["confidence"],tuple(m["evidence_ids"]),m["diagnosis"],m["verifier_weakness"],m["refinement_goal"]) for m in d["failure_modes"]),
        tuple(d["uncertainties"]),d["insufficient_evidence"],d["critic_model"],d["critic_model_digest"],d["critic_config_hash"],d["prompt_version"])


class Counters:
    critic=0; refiner=0; sandbox=0

class Critic:
    def __init__(self,counters,fail=False,wrong=False): self.c=counters;self.fail=fail;self.wrong=wrong
    def diagnose(self,bundle,critic_run_id=None):
        self.c.critic+=1
        if self.fail: raise ValueError("critic failure")
        value=diagnosis()
        if self.wrong: value=dataclasses.replace(value,verifier_id="wrong")
        return value,Path("unused"),{"critic_prompt_hash":"critic-prompt"}
class Refiner:
    def __init__(self,counters,source=CHILD_SOURCE,fail=False):self.c=counters;self.source=source;self.fail=fail
    def refine(self,value,refiner_run_id=None):
        self.c.refiner+=1
        if self.fail: raise ValueError("refiner failure")
        errors=() if self.source else ({"code":"INVALID_JSON"},)
        return SimpleNamespace(source=self.source,static_validation_errors=errors),Path("unused"),{"prompt_hash":"refiner-prompt"}
class Sandbox:
    def __init__(self,counters,passed=True):self.c=counters;self.passed=passed
    def validate(self,source,verifier_id):self.c.sandbox+=1;return {"passed":self.passed,"worker_starts":1,"profile":"admission"}


def pipeline(tmp_path,counters,*,critic_fail=False,refiner_fail=False,source=CHILD_SOURCE,sandbox=True,builder=None):
    return MutationPipeline(output_root=tmp_path,evidence_builder=builder,
        critic_runner_factory=lambda root:Critic(counters,critic_fail),refiner_runner_factory=lambda root:Refiner(counters,source,refiner_fail),
        sandbox_validator_factory=lambda:Sandbox(counters,sandbox))


def test_fake_success_and_short_circuit_branches(tmp_path):
    c=Counters(); result=pipeline(tmp_path/"success",c).mutate(parent(),ref("success"),1000)
    assert result.status=="SUCCESS" and result.admitted and (c.critic,c.refiner,c.sandbox)==(1,1,1)
    c=Counters(); result=pipeline(tmp_path/"critic",c,critic_fail=True).mutate(parent(),ref("critic"),1000)
    assert result.status=="CRITIC_FAILED" and (c.critic,c.refiner,c.sandbox)==(1,0,0)
    c=Counters(); result=pipeline(tmp_path/"refiner",c,refiner_fail=True).mutate(parent(),ref("refiner"),1000)
    assert result.status=="REFINER_FAILED" and (c.critic,c.refiner,c.sandbox)==(1,1,0)
    bad="import os\ndef verify(context):\n    return {'accept': True, 'risk_score': 0.0, 'reason': 'bad'}\n"
    c=Counters(); result=pipeline(tmp_path/"static",c,source=bad).mutate(parent(),ref("static"),1000)
    assert result.status=="STATIC_VALIDATION_FAILED" and c.sandbox==0
    c=Counters(); result=pipeline(tmp_path/"sandbox",c,sandbox=False).mutate(parent(),ref("sandbox"),1000)
    assert result.status=="SANDBOX_VALIDATION_FAILED" and not result.admitted


def test_firewall_provenance_ineligible_noop_and_pipeline_error(tmp_path):
    for split in ("validation","test"):
        c=Counters(); result=pipeline(tmp_path/split,c).mutate(parent(),ref(split,split),1000)
        assert result.status=="INELIGIBLE_EVIDENCE" and (c.critic,c.refiner,c.sandbox)==(0,0,0)
    c=Counters(); result=pipeline(tmp_path/"ineligible",c).mutate(parent(),ref("ineligible",eligible=False),1000)
    assert result.status=="INELIGIBLE_EVIDENCE" and c.critic==0
    mismatch=dataclasses.replace(load_evidence_bundle(BUNDLE_PATH),verifier_id="wrong")
    c=Counters(); result=pipeline(tmp_path/"provenance",c,builder=SimpleNamespace(build=lambda *a,**k:mismatch)).mutate(parent(),dataclasses.replace(ref("provenance"),evidence_bundle_path=None,path="unused"),1000)
    assert result.status=="PROVENANCE_ERROR" and c.critic==0
    c=Counters(); result=pipeline(tmp_path/"noop",c,source=ROOT_SOURCE).mutate(parent(),ref("noop"),1000)
    assert result.status=="SUCCESS" and result.mutation_is_noop
    c=Counters(); bad_builder=SimpleNamespace(build=lambda *a,**k:(_ for _ in ()).throw(RuntimeError("unexpected")))
    result=pipeline(tmp_path/"error",c,builder=bad_builder).mutate(parent(),dataclasses.replace(ref("error"),evidence_bundle_path=None,path="unused"),1000)
    assert result.status=="PIPELINE_ERROR" and c.critic==0


def test_canonical_replay_real_static_and_admission_succeeds(tmp_path):
    c=Counters()
    mutation=MutationPipeline(output_root=tmp_path,critic_runner_factory=lambda root:Critic(c),refiner_runner_factory=lambda root:Refiner(c),static_validator=validate_generated_verifier)
    result=mutation.mutate(parent(),ref("canonical-replay"),1000)
    assert result.status=="SUCCESS" and result.child_verifier_id==CHILD_ID and result.static_validation_passed and result.sandbox_validation_passed
    assert result.sandbox_worker_starts==3 and result.admitted
    assert Path(result.artifact_path,"mutation_result.json").exists()
