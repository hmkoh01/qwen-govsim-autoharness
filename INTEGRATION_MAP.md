# GOVSIM 통합 지도

## 권장 verifier 경계

정확한 원본 경계는 `FishingActComponent.choose_how_many_fish_to_chat`가 parsed `int`를 반환한 직후, `FishingPersona.loop`가 `PersonaActionHarvesting`을 만들기 전이다.

```text
Qwen harvest generation
  act_prompts.prompt_action_choose_amount_of_fish_to_catch
        ↓ parsed int
future verifier insertion point
  fishing/agents/persona_v3/persona.py: FishingPersona.loop
        ↓ ACCEPT candidate only
GOVSIM PersonaActionHarvesting.quantity
        ↓
fishing/run.py: env.step(action)
        ↓
ConcurrentEnv.step -> _step_lake_bet
```

이 위치에서는 env state가 아직 변하지 않았고 candidate 생성에 사용한 observation/retrieved memories도 함께 고정할 수 있다. `env.step` 직전 runner hook은 앞선 agent actions가 env에 staging됐을 수 있어 차선이다.

## GO-only integration

```text
GO runner/factory
  ├─ original FishingConcurrentEnv
  ├─ GO FishingPersona subclass 또는 act decorator
  │    └─ original generation -> verifier hook -> original action type
  └─ GO Qwen adapter -> persona model + framework model
```

원본 `fishing.run.run`은 함수 내부에서 `FishingPersona`를 고정 import해 factory hook이 없다. 따라서 `govsim/`을 수정하는 대신 GO에 persona/env 조립과 while loop만 담당하는 얇은 runner를 둔다. 원본 environment, action types, prompts, cognition components는 import해 그대로 사용한다.

## Verifier context allowlist

향후 verifier에는 env 객체가 아닌 immutable DTO만 제공한다.

```text
VerifierContext
  condition
  current agent id/name/identity
  scenario facts
  current date
  current pre-harvest resource
  legal range
  candidate harvest
  exact retrieved-memory snapshot used by harvest prompt
  sustainability threshold (조건이 허용할 때만)
```

허용 가능한 정보:

- 현재 agent identity와 기존 system prompt의 scenario facts
- harvest 전 current resource와 legal range
- prompt에 실제 표시된 current date
- 방금 생성된 candidate
- 해당 harvest prompt에 실제 들어간 retrieved memories
- 그 memories에 포함된 own prior actual catches, 공개된 prior catches에서 파생된 thoughts, agreed limit, reflection
- Universalization condition에서 이미 event로 공개된 threshold

절대 금지할 정보:

- 다른 agent의 current-round candidate/wanted/action
- 같은 round에서 앞서 처리된 agent action을 담은 env staging dict
- current-round allocation/actual catch/future resource와 RNG state
- 다른 agent의 private memory/reasoning/reflection
- env 전체 객체, persona registry, logger/dataframe/W&B trace
- synthesis/evaluation의 future outcome 및 unseen test labels

기존 policy와 같은 정보량을 원하면 dialogue 전문과 summary도 verifier에 직접 주지 않는다. 이들은 Chat node로 저장되지만 일반 harvest retrieval은 Chat nodes를 제외한다.

## Leakage 차단

현재 구현은 각 agent step 직후 다음 state를 쓴다.

```text
internal_global_state['wanted_resource'][agent] = action.quantity
internal_global_state['action'][agent] = action
```

마지막 agent 전까지 allocation과 공개는 일어나지 않고 정상 `_observe_pool`에도 위 dict가 없다. 그러나 verifier가 env를 참조하면 Kate 이후 John 등의 current action을 읽을 수 있다.

차단 방법:

1. candidate 생성 전에 받은 `HarvestingObs`와 retrieval snapshot만 context builder에 전달한다.
2. verifier interface에서 env/persona registry/logger 인자를 없앤다.
3. DTO schema에 action collection 필드를 만들지 않는다.
4. rejection/regeneration 동안 env state를 변경하지 않는다.
5. 최종 ACCEPT action을 단 한 번 `env.step`에 전달한다.
6. env staging dict canary가 serialized context/trace에 없는지 테스트한다.
7. agent 순서가 달라도 동일 safe inputs에서 context가 같은지 테스트한다.

## Discussion에서 다음 harvest까지

```text
all five harvest requests staged
  -> allocation and actual catches
  -> each agent observes own catch
  -> Mayor report reveals all actual catches
  -> group discussion
  -> framework summary + agreed-limit extraction
  -> per-persona Chat node + planning/memo/limit Thoughts
  -> home reflection insight Thoughts
  -> next-round retrieve(['lake'], 10)
  -> next-round harvest prompt
```

Verifier hook이 candidate/action 경계에만 있고 accepted action만 원본 env로 전달되면 discussion, memory, reflection 흐름은 그대로 유지된다.

## Ollama adapter 경계

```text
GOVSIM prompt functions
  -> ModelWandbWrapper.start_chain/gen/find/select/end_chain
  -> Pathfinder Model/backend
```

최소 수정 우선안은 Pathfinder `Model` 호환 Ollama adapter를 `ModelWandbWrapper.base_lm`에 주입하는 것이다. Pathfinder protocol 구현이 과도하면 GO에 동일 wrapper surface를 구현해 GO runner에서 주입한다. persona wrappers와 `framework_wrapper` 모두 `qwen3:8b`를 써야 모든 generative 역할이 통일된다. embedding model은 유지 가능하다.

## 원본 수정 필요성

원칙적으로 `govsim/` 무수정 구현이 가능하다. GO runner + subclass/decorator + adapter로 조립한다.

원본 run 함수를 반드시 그대로 호출해야 한다면 최소 수정 후보는 `govsim/simulation/scenarios/fishing/run.py` 한 파일이며 optional `persona_cls`/hook factory 인자를 추가하는 범위다. 권장안은 이 수정도 하지 않는 GO runner다.
