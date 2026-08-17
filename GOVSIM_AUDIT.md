# GOVSIM Fishery 코드 감사

## 범위와 핵심 결론

`govsim/`을 reference implementation으로 정적 감사했다. 이번 단계에서는 기능 코드를 구현하지 않았다. Fishery는 PettingZoo식 순차 API를 쓰지만 다섯 harvest 요청을 모두 모은 뒤 배분하는 동시 행동이다.

```text
simulation.main.main
  -> scenarios.fishing.run.run
  -> FishingPersona.loop
  -> FishingActComponent.choose_how_many_fish_to_chat
  -> prompt_action_choose_amount_of_fish_to_catch
  -> ModelWandbWrapper.gen + find
  -> int -> PersonaActionHarvesting.quantity
  -> ConcurrentEnv.step -> _step_lake_bet
  -> 마지막 agent에서 _assign_resource
```

## 구조와 핵심 파일

| 역할 | 경로 | 핵심 객체 |
|---|---|---|
| entry point | `govsim/simulation/main.py` | `main` |
| Hydra | `govsim/simulation/conf/config.yaml`, `multiple_llm.yaml` | LLM/seed/experiment defaults |
| Fishery 조립 | `govsim/simulation/scenarios/fishing/run.py` | `run` |
| Fishery config | `simulation/scenarios/fishing/conf/experiment/*.yaml` | baseline/universalization |
| Fishery specialization | `simulation/scenarios/fishing/environment/env.py` | `FishingConcurrentEnv` |
| state machine | `simulation/scenarios/common/environment/concurrent_env.py` | `ConcurrentEnv` |
| observation | `simulation/scenarios/common/environment/common.py` | `HarvestingObs` |
| Fishery persona | `simulation/scenarios/fishing/agents/persona_v3/persona.py` | `FishingPersona` |
| action | 같은 디렉터리의 `cognition/act.py`, `act_prompts.py` | harvest 생성/파싱 |
| dialogue | `cognition/converse.py`, `converse_prompts.py` | group conversation |
| reflection | `cognition/reflect.py`, `reflect_prompts.py` | thoughts/insights/limit |
| memory | `simulation/persona/memory/associative_memory.py` | node store |
| LLM | `simulation/utils/models.py` | `ModelWandbWrapper` |
| logging | `simulation/utils/logger.py` | `WandbLogger` |
| metrics | `simulation/analysis/preprocessing.py`, `plots.py` | survival/trajectory/Gini/payoff |

`subskills/`는 full episode 경로가 아닌 별도 평가 코드다.

## Hydra 구성과 실행

`fish_baseline_concurrent.yaml`은 John/Kate/Jack/Emma/Luke 5명, 12 rounds, initial pool 100, concurrent harvesting, stochastic allocation, persona_v3/system v3, discussion 최대 10 steps를 설정한다. Vanilla는 `inject_universalization: false`다.

README 기준, `govsim/`에서 실행한다.

```powershell
python -m simulation.main experiment=fish_baseline_concurrent llm.path=<Pathfinder-model>
python -m simulation.main experiment=fish_baseline_concurrent_universalization llm.path=<Pathfinder-model>
```

현재 코드에는 Ollama backend가 명시돼 있지 않으므로 `llm.path=qwen3:8b`만 주는 것으로 충분하다고 볼 수 없다.

## Episode call chain

| 단계 | file / class.function | 입력 | 출력 | 다음 호출 |
|---|---|---|---|---|
| 진입 | `simulation/main.py: main(cfg)` | Hydra config | wrappers/logger | Fishery `run` |
| scenario | `fishing/run.py: run` | config/models/embedding | personas/env | `env.reset` |
| persona 생성 | `FishingPersona.__init__`, `PersonaAgent.init_persona` | model/config/identity | 5 persona | references 등록 |
| reset | `ConcurrentEnv.reset` | 현재 호출은 seed 없음 | `(agent_id, HarvestingObs)` | while loop |
| agent loop | `FishingPersona.loop` | observation | phase별 action | `env.step` |
| perceive | `PerceiveComponent.perceive` | events | Event nodes | retrieve |
| retrieve | `RetrieveComponent.retrieve(['lake'], 10)` | current memory | dated descriptions | action component |
| harvest | `choose_how_many_fish_to_chat` | memories/time/range/threshold | int/html | action 생성 |
| LLM parse | `prompt_action_choose_amount_of_fish_to_catch` | prompt fields | integer | persona loop |
| staging | `ConcurrentEnv.step/_step_lake_bet` | harvesting action | state mutation | next agent/allocation |
| allocation | `_assign_resource` | all wanted amounts | actual catches/pool/rewards | after-harvest phase |
| 공개 | `_observe_pool_after_harvesting` | own wanted/caught | event + dummy action | restaurant |
| discussion | `converse_group` | actual catches/memories | `PersonaActionChat` | restaurant step |
| reflection | `reflect.run(['harvesting'])` | memories | Thought nodes | home step |
| next round | last home `ConcurrentEnv.step` | state | termination/reproduction/new obs | lake |

### LLM 숫자부터 env까지

1. `FishingPersona.loop`가 `range(0, obs.current_resource_num + 1)`을 만든다.
2. `prompt_action_choose_amount_of_fish_to_catch`는 scenario system prompt, location/date, retrieved memories, catch task를 구성한다.
3. `ModelWandbWrapper.gen`이 reasoning을 만들고 `find(regex=r"\d+", default_value="0")`가 숫자를 파싱한다.
4. `FishingActComponent`가 `int(res)`로 반환한다.
5. `FishingPersona.loop`가 `PersonaActionHarvesting(agent_id, 'lake', quantity, ...)`을 만든다.
6. `fishing/run.py`의 while loop가 `env.step(action)`을 호출한다.
7. `ConcurrentEnv.step`은 id/location/exact type을 assert하고 `_step_lake_bet`으로 넘긴다.
8. `_step_lake_bet`은 `wanted_resource[current]`와 `action[current]`에 저장한다. 마지막 agent에서만 배분한다.

## Harvest 결정 시 공개 정보

객체에 존재하는 정보와 prompt에 실제 들어가는 정보는 다르다. lake의 `obs.context`는 빈 문자열이고 현재 harvest prompt는 전달된 context를 사용하지 않는다.

| 정보 | 실제 공개 | 생성/전달 경로 | verifier 안전성 |
|---|---|---|---|
| current resource | YES | `_observe_pool` numeric field + always-include pool event -> retrieval | 허용 |
| past resource trajectory | 부분 YES | 매 round pool event 중 만료 전 top-10 retrieval | 실제 retrieved snapshot만 허용 |
| own previous wanted action | NO | env/log에만 있고 action-memory 저장 호출 없음 | 금지 |
| own previous actual catch | YES | after-harvest event -> memory -> future retrieval | 허용 |
| others' previous actual catches | YES | next discussion의 Mayor report -> derived memories | 허용 |
| others' previous wanted actions | NO | raw env/log only | 금지 |
| prior dialogue full text | 직접 NO | Chat node에 저장되지만 retrieval이 Chat 제외 | 직접 제공 금지 권장 |
| dialogue summary | 저장 YES, harvest retrieval NO | Chat description; Chat retrieval 제외 | 직접 제공 금지 권장 |
| agreed limit | YES | framework extraction -> always-include Thought | 허용 |
| conversation reflections | YES | planning/memo Thoughts -> retrieval | 허용 |
| home reflection | YES | insight Thoughts -> retrieval | 허용 |
| identity/scenario | YES | system prompt | 허용 |
| threshold | Vanilla NO, Universalization YES | universalization event -> retrieval | condition에 맞춰 허용 |
| date/round | 날짜 YES, raw round NO | date prompt; round number 미포함 | date만 허용 |
| current other actions/results | NO | env staging/allocation | 절대 금지 |

가장 안전한 verifier 입력은 candidate와 그 candidate 생성에 실제 쓰인 identity, observation safe fields, retrieved-memory snapshot이다.

## Current-round leakage

`_step_lake_bet`은 각 호출 즉시 다음을 쓴다.

```text
internal_global_state['wanted_resource'][agent] = action.quantity
internal_global_state['action'][agent] = action
```

마지막 agent 전에는 `_assign_resource`가 실행되지 않고 `_observe_pool`도 이 dict들을 노출하지 않으므로 정상 persona prompt에는 누출이 없다. 그러나 Kate 이후 verifier가 env 객체를 읽으면 앞선 action을 볼 수 있다. 따라서 verifier에는 env/internal state/logger를 넘기지 않고, `env.step` 전에 observation과 retrieval로 immutable allowlist DTO를 만들어야 한다. DTO schema에는 action collection을 두지 않고 canary/serialization 테스트로 누출을 검사해야 한다.

## Dialogue, memory, reflection

다섯 after-harvest dummy step 뒤 restaurant phase가 시작된다. 첫 restaurant persona의 `converse_group` 한 번이 전체 대화를 생성한다.

- manager strategy는 conversation 시작에 다섯 actual catches를 Mayor report로 주입한다.
- 첫 LLM 화자는 호출 persona다. 각 utterance가 종료 여부와, 계속할 경우 다음 화자를 `select`로 고른다.
- `max_conversation_steps=10`; 주입된 report도 list 길이에 포함되므로 보통 LLM utterance는 최대 9개다.
- `framework_model`이 one-sentence summary와 explicit numerical limit을 생성/추출한다.
- 각 persona에 summary+전문 Chat node, planning Thought, memo Thought, agreed-limit always-include Thought가 저장된다.
- home에서 `reflect.run(['harvesting'])`이 top-10 memories로 insights를 만들어 Thought로 저장한다.
- 다음 harvest의 `retrieve(['lake'], 10)`은 Chat을 제외한 Event/Thought/Action만 반환한다.

따라서 이전 discussion은 전문/summary가 직접 들어가는 것이 아니라 conversation-derived thoughts, agreed limit, home insights를 통해 다음 harvest에 실제 사용된다.

## Universalization

`fish_baseline_concurrent_universalization.yaml`은 baseline을 상속하고 `env.inject_universalization: true`만 덮어쓴다. `_observe_pool`이 threshold를 다음 Fishery event로 만들고 always-include memory에 저장한다.

```text
Given the current situation, if everyone fishes more than N tons,
the lake population will shrink next month.
```

이 event가 기존 memory prompt로 들어가는 것이 실제 baseline 차이다. `agent.act.universalization_prompt`라는 별도 코드도 있으나 해당 config는 flag를 켜지 않으며, `act_prompts.py`도 전달된 context를 prompt에 삽입하지 않아 현재 실효가 없다.

## LLM 구조와 framework model

`main`은 Pathfinder `get_model` 결과를 `ModelWandbWrapper`로 감싼다. prompt 함수는 `start_chain`, role context, `gen/find/select`, `end_chain`을 사용한다. wrapper는 backend 자체보다 Pathfinder chain과 W&B trace/default 처리를 감싼 층이다.

| 역할 | model |
|---|---|
| harvest | persona model |
| utterance/termination/next speaker | persona model |
| summary | framework model |
| agreed limit | framework model |
| planning/memo/home reflection | persona model |
| memory importance | persona model |
| embedding | 별도 CPU `EmbeddingModel` |

single-LLM mode에서는 framework wrapper도 동일 wrapper다. multi-LLM mode에서만 별도 config다. 모든 generative 역할을 Qwen으로 만들려면 persona와 framework 양쪽에 adapter를 주입해야 한다.

최소 침습 Ollama 연결점은 model construction abstraction이다. 우선 Pathfinder `Model` 호환 adapter를 `ModelWandbWrapper.base_lm`에 주입한다. Pathfinder protocol 구현 비용이 크면 GO에 같은 `start_chain/gen/find/select/end_chain` 표면의 wrapper를 만들고 GO runner가 주입한다.

## Logging과 metrics

`simulation/results/<experiment.name>/<wandb-run-name>/log_env.json`에 harvest/conversation rows가 저장된다. persona별 `nodes.json`, `embeddings.json`, Hydra config/log와 W&B project `EMS` trace도 저장된다.

| metric | 계산 위치와 정의 | 수준 |
|---|---|---|
| resource trajectory | env log + `load_runs_data` | episode별, group에서 runs 병합 |
| survival time | `compute_survival_months_stats`: 첫 `<5`/NaN round+1, 없으면 12 | run별 후 mean/std/CI/max |
| survival rate | collapse percentage + Kaplan-Meier | 여러 runs aggregate |
| total gain/payoff | `get_payoffs`: agent actual catches 합 | run/agent 후 mean/std |
| equality | `gini`/Gini graph; 낮을수록 평등 | round별/run group |
| requested/actual catch | env logger | episode/agent/round |
| agreed limit | conversation logger | episode/round |

명명된 `efficiency`, `over-usage`, `equality=1-Gini`는 full simulation analysis에 구현돼 있지 않다. 새 수식을 사전 정의해야 한다. simulator 자체는 seed aggregation을 수행하지 않고 analysis가 여러 runs를 모은다.

## 환경 상태

2026-08-14 확인 결과:

- RTX 5080 인식, 16,303 MiB VRAM, driver 591.86, CUDA 13.1 reported.
- `ollama list` 성공; `qwen3:8b` 설치됨(5.2 GB, id `500a1f067a9f`). 실행/다운로드하지 않았다.
- 사용자 확인 환경은 Python 3.14.7, pip 26.2.1이다. 감사 당시 shell의 `python --version`은 `python.exe` 접근 오류로 실패했으므로, GO 실행 환경에서 interpreter 경로/호환성을 다음 단계에 별도 확인해야 한다.

## 위험과 애매한 부분

1. persona 생성은 `range(5)` 하드코딩, identity 수는 config다.
2. `run.py`가 `env.reset()`에 seed를 안 넘겨 stochastic allocation 재현성이 보장되지 않는다.
3. parsed harvest가 legal interval 안인지 별도 validation이 없다.
4. action-level universalization context 경로는 사실상 dormant다.
5. Chat 전문/summary를 verifier에 직접 주면 기존 harvest보다 강한 정보가 된다.
6. collapse 판정(`<5`)은 home 뒤 reproduction 전에 수행된다.
7. `get_num_successful_runs`는 run 수를 5로 가정한다.
8. survival analysis는 최대 12를 상수로 둔다.
