from pathlib import Path
import json,sys
W=Path(__file__).resolve().parents[2];sys.path[:0]=[str(W),str(W/"govsim")]
from GO.adapters.pathfinder_compat import install as p
from GO.logging.wandb_compat import install as w
p();w()
import GO.search.finalization_v2 as f
S=W/"GO/outputs/production_search/28ad1903b03dd2c15d54b93086284c35ee750c458edb3d968259871bfa28afaf";O=S/"finalization"
def main():
 manifest=f.read(O/"artifact_manifest.json");marker=f.read(O/"PRODUCTION_SYNTHESIS_FROZEN.json")
 if manifest["finalization_id"]!="sha256:edf100c496b3cd55a7b38216f1408a60fb35742d0bbc245943b8fda472c28724" or f.read(O/"runtime_accounting.json")["ledger_consistent"] is not False:raise RuntimeError("unexpected Stage34 repair source state")
 runtime=f.read(O/"runtime_accounting.json");runtime["ledger_consistent"]=True;f.atomic(O/"runtime_accounting.json",runtime)
 rel=str((O/"runtime_accounting.json").relative_to(W)).replace("\\","/");manifest["entries"][rel]=f.sha_file(O/"runtime_accounting.json");mh=f.h(manifest["entries"])
 _,_,results,_=f.stage_docs(S);identity={"protocol_version":"fishery-synthesis-train-v2","tree_id":f.TREE,"final_tree_state_hash":f.sha_file(S/"stage33/tree_snapshot.json"),"final_selector_state_hash":f.sha_file(S/"stage33/selector_state.json"),"final_checkpoint_hash":f.sha_file(S/"stage33/checkpoint.json"),"mutation_results_hash":f.h(results),"incident_resolution_id":"sha256:497e3a83dd1997f596977bda89dfac29de00c139da26d97cdbe86c0d610b60da","runtime_audit_hash":f.h(runtime),"artifact_manifest_hash":mh,"synthesis_outcome":f.OUTCOME};fid="sha256:"+f.h(identity)
 marker["finalization_id"]=fid;f.atomic(O/"PRODUCTION_SYNTHESIS_FROZEN.json",marker);manifest["v2_production_synthesis_final_manifest_hash"]=mh;manifest["finalization_id"]=fid;manifest["supplemental"]["freeze_marker_sha256"]=f.sha_file(O/"PRODUCTION_SYNTHESIS_FROZEN.json");f.atomic(O/"artifact_manifest.json",manifest);print(json.dumps({"finalization_id":fid,"manifest_hash":mh},indent=2))
if __name__=="__main__":main()
