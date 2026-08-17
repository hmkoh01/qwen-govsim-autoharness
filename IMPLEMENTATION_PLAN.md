# GO 구현 계획

## 비교 목표

동일한 GOVSIM Fishery(5 agents, 최대 12 rounds)에서 다음을 비교한다.

1. Qwen3-8B Vanilla
2. Qwen3-8B + 기존 GOVSIM Universalization
3. Qwen3-8B + 자동 합성 Sustainability Action Verifier

Verifier는 policy가 아니라 Qwen candidate의 ACCEPT/REJECT만 수행한다. Qwen weights는 학습하지 않고 Python verifier code를 합성·평가·개선한다.

## 원칙

- 모든 신규 코드는 `GO/`, `govsim/`은 reference로 유지한다.
- 기존 prompt/persona/dialogue/reflection/memory/environment semantics를 유지한다.
- 세 조건에서 model/decode/seeds/agent order/allocation/logging을 통제한다.
- verifier는 immutable allowlist context만 받는다.
- primary objective는 survival이다.
- 합성 code는 제한된 별도 process/sandbox에서 실행한다.

## 단계별 계획

### 1. Ollama integration

GO model factory/adapter를 만들고 `qwen3:8b`를 persona와 framework model 모두에 연결한다. `gen/find/select` parsing, stop 처리, Qwen thinking output, timeout, token logging을 contract test한다. embedding은 유지한다. Python 3.14.7에서 pinned dependencies 호환성도 먼저 확인한다.

### 2. Vanilla baseline

`fish_baseline_concurrent` semantics를 사용하고 `inject_universalization=false`, verifier disabled를 강제한다. GO runner는 `env.reset(seed=seed)`를 명시해 원본의 unseeded `RandomState(None)` 문제를 세 조건 공통으로 바로잡는다.

### 3. Universalization baseline

기존 config처럼 `env.inject_universalization=true`만 적용한다. 새 prompt를 만들지 않고 threshold always-include event 경로를 재사용한다. dormant `agent.act.universalization_prompt`는 켜지 않는다.

### 4. Verifier runtime interface

`VerifierContext`와 `VerifierDecision(ACCEPT/REJECT, reason, metadata)` schema를 정의한다. parsed int 직후/action object 전 hook을 둔다. env와 다른 persona 상태 접근은 interface 수준에서 금지한다.

### 5. Rejection/regeneration loop

REJECT 시 safe context와 제한된 feedback으로 재생성한다. 최대 retries, repeated candidate, timeout/parser failure, no-accept fallback을 사전 정의한다. reject된 candidate는 env에 전달하지 않고 token/latency/rejection 수를 기록한다.

### 6. Rollout evaluator

fixed train seeds에서 episode rollout을 수행한다. primary score는 원본 collapse semantics에 맞춘 survival time/rate다. tie-breaker는 total actual gain, Gini, rejection burden 등으로 사전 등록한다.

### 7. Critic

실패 rollout에서 collapse 직전 safe trajectory와 verifier decisions를 분석한다. current-round hidden actions와 unseen outcomes는 주지 않는다. 코드 결함과 행동 가설을 분리한다.

### 8. Refiner

current verifier와 critic feedback으로 새 Python verifier를 제안한다. harvest 숫자를 직접 출력하거나 side effect/global state를 쓰는 코드는 validation에서 거부한다.

### 9. Verifier-code sandbox

network/filesystem/process 접근을 제한한 별도 process에서 실행한다. CPU/time/memory/output 제한, import allowlist, AST checks, deterministic input을 적용한다. timeout/error fallback을 명시한다.

### 10. Hypothesis tree

각 verifier version을 parent/child, rationale, code hash, evaluation set, metrics와 함께 저장한다. 중복 code와 데이터 오염을 막는다.

### 11. Thompson sampling

경쟁 branch 선택에 posterior sampling을 사용한다. reward는 survival 중심으로 고정하고 evaluation budget과 seed noise를 기록한다.

### 12. Verifier synthesis training

train seeds에서 critic/refiner/evaluator loop를 실행한다. Qwen weights는 변경하지 않는다. best selection은 validation seeds로 하고 test seeds는 접근하지 않는다.

### 13. Unseen-seed evaluation

세 조건을 동일 unseen seeds, model settings, allocation seeds로 paired 비교한다. model seed와 env seed를 분리 기록하고 confidence intervals를 보고한다.

### 14. Analysis / plots

resource trajectory, survival time, 12-round survival rate, total actual gain, requested/actual harvest, Gini, rejection rate/retries를 출력한다. 기존 코드에 공식 정의가 없는 efficiency/over-usage는 구현 전에 수식을 고정한다. core `log_env.json` 호환성을 유지하고 verifier sidecar log를 둔다.

## 향후 제안 구조

이번 단계에서는 생성하지 않는다.

```text
GO/
  configs/
  adapters/
  runtime/
  runners/
  synthesis/
  sandbox/
  evaluation/
  analysis/
  tests/
```

## 공정성 체크리스트

- 동일 `qwen3:8b` digest/Ollama/settings
- 동일 identities/system prompt v3
- 동일 12 rounds/initial pool 100
- 동일 seed별 stochastic allocation
- same-seed paired conditions
- Universalization만 기존 threshold event 추가
- learned condition만 verifier/retry 추가
- discussion/reflection/memory 경로 불변
- current-round leakage tests 통과
- test seeds는 synthesis/selection 중 접근 금지

## 구현 전 확정할 사항

1. Learned verifier에 numeric threshold를 직접 줄지 여부. 엄격한 정보 동등성은 실제 retrieved memory만 허용한다.
2. 최대 regeneration 수와 no-accept fallback.
3. survival 동률 시 보조 objective 순위.
4. efficiency와 over-usage 수식.
5. Ollama seed 및 Qwen thinking/parser 정책.
6. W&B online 유지 여부.
7. Python 3.14.7과 원본 pinned stack의 호환성 및 interpreter 경로.

이번 audit 단계에서는 위 항목을 구현하지 않는다. 다음 승인 후 Ollama adapter와 Vanilla smoke test부터 순차적으로 진행한다.
