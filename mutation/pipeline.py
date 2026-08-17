from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import asdict
from pathlib import Path

from omegaconf import OmegaConf

from GO.critic import CriticEvidenceBuilder, CriticPromptView, QwenCriticRunner, stable_verifier_source_id
from GO.critic.evidence_schemas import canonical_json
from GO.refiner import QwenRefinerRunner, RefinerInput, validate_generated_verifier
from GO.runners.run_fishery import WORKSPACE

from .admission import SandboxAdmissionValidator
from .bundle_loader import load_evidence_bundle
from .schemas import EvaluationArtifactRef, MutationResult, MutationStatus, VerifierArtifact
from .storage import MutationArtifactStorage


class MutationProvenanceError(ValueError): pass


def _config_hash(path: Path, section: str) -> str:
    value = OmegaConf.to_container(OmegaConf.load(path)[section], resolve=True)
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()


def stable_mutation_id(parent_id, evaluation_id, seed_id, bundle_hash, critic_hash, refiner_hash):
    payload = canonical_json({"parent_verifier_id":parent_id,"evaluation_id":evaluation_id,"seed_id":seed_id,
        "evidence_bundle_hash":bundle_hash,"critic_config_hash":critic_hash,"refiner_config_hash":refiner_hash,
        "critic_prompt_version":"critic-v3-constrained-evidence-refs","refiner_prompt_version":"refiner-v5-context-v2"})
    return "sha256:" + hashlib.sha256(payload.encode()).hexdigest()


def _sanitize(exc):
    return f"{type(exc).__name__}: {str(exc).splitlines()[0]}"[:500]


class MutationPipeline:
    def __init__(self, *, output_root: Path | None = None, evidence_builder=None,
                 critic_runner_factory=None, refiner_runner_factory=None, static_validator=None, sandbox_validator_factory=None,
                 artifact_storage: MutationArtifactStorage | None = None):
        self.output_root = output_root or WORKSPACE / "GO/outputs/mutations"
        self.artifact_storage = artifact_storage or MutationArtifactStorage(self.output_root)
        self.evidence_builder = evidence_builder or CriticEvidenceBuilder()
        self.critic_runner_factory = critic_runner_factory or (lambda root: QwenCriticRunner(output_root=root))
        self.refiner_runner_factory = refiner_runner_factory or (lambda root: QwenRefinerRunner(output_root=root))
        self.static_validator = static_validator or validate_generated_verifier
        self.sandbox_validator_factory = sandbox_validator_factory or (lambda: SandboxAdmissionValidator(WORKSPACE/"GO/configs/sandbox.yaml"))
        self.critic_hash = _config_hash(WORKSPACE/"GO/configs/critic.yaml", "critic")
        self.refiner_hash = _config_hash(WORKSPACE/"GO/configs/refiner.yaml", "refiner")

    def _stable_mutation_id(self,parent_id,evaluation_id,seed_id,bundle_hash):
        return stable_mutation_id(parent_id,evaluation_id,seed_id,bundle_hash,self.critic_hash,self.refiner_hash)

    @classmethod
    def production(cls, **dependencies):
        """Production constructor with the fixed short Windows-safe artifact root."""
        if "output_root" in dependencies or "artifact_storage" in dependencies:
            raise ValueError("production mutation storage root is fixed")
        return cls(artifact_storage=MutationArtifactStorage.production(WORKSPACE), **dependencies)

    def _bundle(self, ref, seed_id):
        if ref.evidence_bundle_path:
            return load_evidence_bundle(Path(ref.evidence_bundle_path))
        return self.evidence_builder.build(Path(ref.path), seed_id, split=ref.split, write_artifact=False)

    def mutate(self, parent: VerifierArtifact, evaluation: EvaluationArtifactRef, seed_id: int) -> MutationResult:
        started = time.perf_counter(); calls = {"critic":0,"refiner":0,"sandbox":0}
        bundle = None; mutation_id = self._stable_mutation_id(parent.verifier_id,evaluation.evaluation_id,seed_id,None)
        tmp = None; final = None
        state = {"child":None,"diagnosis":None,"critic_prompt":None,"refiner_prompt":None,"static":None,"sandbox":None}
        try:
            if stable_verifier_source_id(parent.source) != parent.verifier_id:
                raise MutationProvenanceError("parent source ID mismatch")
            if evaluation.split != "train":
                return self._early(parent,evaluation,seed_id,mutation_id,MutationStatus.INELIGIBLE_EVIDENCE,"SPLIT_FIREWALL",started)
            if not evaluation.eligible_for_critic or evaluation.configured_max_rounds < 12 or evaluation.terminal_reason in {"max_rounds","runner_error"}:
                return self._early(parent,evaluation,seed_id,mutation_id,MutationStatus.INELIGIBLE_EVIDENCE,"INELIGIBLE_EPISODE",started)
            bundle = self._bundle(evaluation, seed_id)
            bundle_hash = bundle.sha256()
            mutation_id = self._stable_mutation_id(parent.verifier_id,evaluation.evaluation_id,seed_id,bundle_hash)
            tmp, final = self._begin(mutation_id)
            self._write_inputs(tmp,parent,evaluation,bundle)
            if bundle.split != "train" or not bundle.eligible_for_critic or not 1 <= len(bundle.evidence_items) <= 5:
                return self._finish(tmp,final,self._result(parent,evaluation,seed_id,mutation_id,MutationStatus.INELIGIBLE_EVIDENCE,"evidence","INVALID_EVIDENCE",started,calls,bundle_hash,state))
            if bundle.verifier_id != parent.verifier_id:
                return self._finish(tmp,final,self._result(parent,evaluation,seed_id,mutation_id,MutationStatus.PROVENANCE_ERROR,"provenance","VERIFIER_ID_MISMATCH",started,calls,bundle_hash,state))
            critic = self.critic_runner_factory(tmp/"critic"); calls["critic"] += 1
            try: diagnosis, _, critic_meta = critic.diagnose(bundle, critic_run_id="generation")
            except Exception as exc:
                metadata_path = tmp/"critic"/"generation"/"metadata.json"
                if metadata_path.exists():
                    failed_meta = json.loads(metadata_path.read_text(encoding="utf-8"))
                    state["critic_prompt"] = failed_meta.get("critic_prompt_hash")
                return self._finish(tmp,final,self._result(parent,evaluation,seed_id,mutation_id,MutationStatus.CRITIC_FAILED,"critic",type(exc).__name__,started,calls,bundle_hash,state,_sanitize(exc)))
            state.update({"diagnosis":diagnosis.stable_id(),"critic_prompt":critic_meta.get("critic_prompt_hash")})
            if diagnosis.input_bundle_hash != bundle_hash or diagnosis.verifier_id != parent.verifier_id:
                return self._finish(tmp,final,self._result(parent,evaluation,seed_id,mutation_id,MutationStatus.CRITIC_FAILED,"critic","DIAGNOSIS_PROVENANCE",started,calls,bundle_hash,state))
            view = CriticPromptView.from_bundle(bundle)
            refiner = self.refiner_runner_factory(tmp/"refiner"); calls["refiner"] += 1
            try: candidate, _, refiner_meta = refiner.refine(RefinerInput(parent.source,diagnosis,view),refiner_run_id="generation")
            except Exception as exc:
                return self._finish(tmp,final,self._result(parent,evaluation,seed_id,mutation_id,MutationStatus.REFINER_FAILED,"refiner",type(exc).__name__,started,calls,bundle_hash,state,_sanitize(exc)))
            state["refiner_prompt"] = refiner_meta.get("prompt_hash")
            if not candidate.source:
                code = candidate.static_validation_errors[0]["code"] if candidate.static_validation_errors else "NO_SOURCE"
                return self._finish(tmp,final,self._result(parent,evaluation,seed_id,mutation_id,MutationStatus.REFINER_FAILED,"refiner",code,started,calls,bundle_hash,state))
            child_id = stable_verifier_source_id(candidate.source); state["child"] = child_id
            static = self.static_validator(candidate.source); state["static"] = static.passed
            validation = tmp/"validation"; validation.mkdir(exist_ok=True)
            (validation/"static_validation.json").write_text(json.dumps(static.to_dict(),ensure_ascii=False,indent=2),encoding="utf-8")
            if not static.passed:
                code = static.errors[0].code if static.errors else "STATIC_FAILED"
                return self._finish(tmp,final,self._result(parent,evaluation,seed_id,mutation_id,MutationStatus.STATIC_VALIDATION_FAILED,"static_validation",code,started,calls,bundle_hash,state))
            sandbox = self.sandbox_validator_factory()
            report = sandbox.validate(candidate.source, child_id); calls["sandbox"] = int(report.get("worker_starts",getattr(sandbox,"worker_starts",0)))
            state["sandbox"] = bool(report.get("passed"))
            (validation/"sandbox_validation.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
            status = MutationStatus.SUCCESS if state["sandbox"] else MutationStatus.SANDBOX_VALIDATION_FAILED
            return self._finish(tmp,final,self._result(parent,evaluation,seed_id,mutation_id,status,None if state["sandbox"] else "sandbox","SANDBOX_ADMISSION" if not state["sandbox"] else None,started,calls,bundle_hash,state))
        except MutationProvenanceError as exc:
            return self._early(parent,evaluation,seed_id,mutation_id,MutationStatus.PROVENANCE_ERROR,"PARENT_SOURCE_ID",started,_sanitize(exc))
        except Exception as exc:
            if tmp and final:
                return self._finish(tmp,final,self._result(parent,evaluation,seed_id,mutation_id,MutationStatus.PIPELINE_ERROR,"pipeline",type(exc).__name__,started,calls,bundle.sha256() if bundle else None,state,_sanitize(exc)))
            return self._early(parent,evaluation,seed_id,mutation_id,MutationStatus.PIPELINE_ERROR,type(exc).__name__,started,_sanitize(exc))

    def _begin(self, mutation_id):
        return self.artifact_storage.begin(mutation_id)

    def _write_inputs(self,tmp,parent,evaluation,bundle):
        root=tmp/"input";root.mkdir();(root/"parent_verifier.py").write_bytes(parent.source.encode())
        (root/"parent.json").write_text(json.dumps(asdict(parent),ensure_ascii=False,indent=2),encoding="utf-8")
        value=asdict(evaluation);value["synthetic_fixture"]=evaluation.synthetic_fixture
        (root/"evaluation_ref.json").write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding="utf-8")
        (root/"evidence_bundle.json").write_text(bundle.to_json(),encoding="utf-8")
        (root/"critic_prompt_view.json").write_text(CriticPromptView.from_bundle(bundle).to_json(),encoding="utf-8")

    def _result(self,parent,evaluation,seed_id,mid,status,stage,code,started,calls,bundle_hash,state,error=None):
        admitted=status is MutationStatus.SUCCESS
        return MutationResult(mid,status.value,stage,code,error,parent.verifier_id,state["child"],state["child"]==parent.verifier_id if state["child"] else False,
            evaluation.evaluation_id,seed_id,bundle_hash,state["diagnosis"],state["critic_prompt"],state["refiner_prompt"],state["static"],state["sandbox"],admitted,
            calls["critic"],calls["refiner"],calls["sandbox"],round(time.perf_counter()-started,6),"",False,False,"admission" if state["sandbox"] is not None else None)

    def _finish(self,tmp,final,result):
        result=MutationResult(**{**result.to_dict(),"artifact_path":str(final)})
        (tmp/"mutation_result.json").write_text(json.dumps(result.to_dict(),ensure_ascii=False,indent=2),encoding="utf-8")
        (tmp/"status.json").write_text(json.dumps({"status":"complete","result":result.status}),encoding="utf-8")
        self.artifact_storage.finalize(tmp,final); return result

    def _early(self,parent,evaluation,seed_id,mid,status,code,started,error=None):
        tmp,final=self._begin(mid); result=MutationResult(mid,status.value,status.value.lower(),code,error,parent.verifier_id,None,False,evaluation.evaluation_id,seed_id,None,None,None,None,None,None,False,0,0,0,round(time.perf_counter()-started,6),str(final))
        return self._finish(tmp,final,result)
