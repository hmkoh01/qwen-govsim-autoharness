from __future__ import annotations
from collections import deque
import dataclasses

class FakeMutationPipeline:
 def __init__(self,results):self.results=deque(results);self.calls=[]
 def mutate(self,parent,evaluation_artifact,seed_id):
  self.calls.append((parent.verifier_id,evaluation_artifact.evaluation_id,seed_id))
  if not self.results:raise RuntimeError("fake mutation script exhausted")
  value=self.results.popleft()
  if isinstance(value,Exception):raise value
  if value.parent_verifier_id=="$SELECTED":value=dataclasses.replace(value,parent_verifier_id=parent.verifier_id)
  return value
class FakeTrainEvaluator:
 def __init__(self,results):self.results=dict(results);self.calls=[]
 def evaluate(self,verifier_id,source_artifact_ref,*,split="train"):
  self.calls.append((verifier_id,split))
  value=self.results[verifier_id]
  if isinstance(value,Exception):raise value
  return value
