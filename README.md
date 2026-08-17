# GOVSIM Fishery × local Qwen3-8B sustainability experiments

이 저장소는 [GOVSIM](https://github.com/giorgiopiatti/GovSim)의 Fishery 시나리오에서 로컬 Ollama `qwen3:8b`를 사용해 5개 에이전트의 지속가능성 및 거버넌스 행동을 실험한 연구·실습 프로젝트입니다. 원래의 Vanilla 조건과 GOVSIM Universalization 조건을 비교하며, verifier, critic/refiner, mutation, sandbox, search 및 frozen production protocol 관련 실험 코드와 산출물을 함께 보존합니다.

이 코드는 연구용·실험용 상태입니다. 프로토콜, seed, prompt, evaluator, verifier와 생성 artifact는 과학적 재현성 때문에 의도적으로 고정되어 있습니다.

## 환경

- Python 3.11 계열(기존 실행 환경 기록: `environment/python_version.txt`)
- 프로젝트 전용 virtual environment
- Ollama와 `qwen3:8b`
- GOVSIM Fishery
- 5 agents

코드는 GOVSIM checkout과 실험 패키지가 같은 상위 디렉터리에 있는 기존 레이아웃을 전제로 합니다. Python import와 frozen artifact가 실험 패키지 이름 `GO`를 사용하므로 아래처럼 배치해야 합니다.

```text
workspace/
├── GO/       # 이 디렉터리의 내용
└── govsim/   # upstream GOVSIM checkout
```

현재 작업 사본의 디렉터리명이 `GO1`이라면 공개용 checkout에서 `GO`로 배치해야 기존 entry point가 그대로 동작합니다. 이 README는 scientific code를 바꾸지 않기 위해 코드 내부의 `GO` import를 수정하지 않습니다.

## 주요 실험 구성

- **Vanilla**: 원 GOVSIM Fishery 의미론과 5개 persona를 유지한 local Qwen 실행입니다.
- **GOVSIM Universalization**: Fishery의 threshold-event universalization 조건을 활성화한 비교 실험입니다.
- **Sustainability pipeline**: train-only evidence, Critic, structured Refiner, static validation, generated-verifier process sandbox, mutation/search 및 production admission/finalization protocol을 포함합니다.
- **Frozen protocols**: 버전별 production training/admission, evaluation equivalence와 root carry-forward 기록을 보존합니다.

## 프로젝트 구조

```text
GO/
├── adapters/      # Ollama 및 GOVSIM/pathfinder 호환 어댑터
├── baselines/     # 기준 manifest
├── configs/       # 실행·평가·mutation·sandbox 설정
├── critic/        # 실패 근거 구성과 Critic 계약/실행
├── environment/   # 기존 Python 및 dependency 환경 기록
├── evaluation/    # rollout evaluator, schema와 seed 정의
├── logging/       # 로컬 event logger와 W&B 호환 shim
├── mutation/      # verifier mutation pipeline과 저장 계약
├── outputs/       # 실험 결과, 평가, admission/search artifact
├── pm/            # content-addressed mutation attempt artifact
├── protocols/     # frozen production protocol과 manifest
├── refiner/       # structured verifier-source 생성/검증
├── runners/       # Fishery 실행 entry point
├── runtime/       # verifier context, retry 및 runtime 계약
├── sandbox/       # 생성 verifier 격리 실행
├── search/        # hypothesis tree, selector와 persistence
├── tests/         # pytest 회귀·계약·artifact 테스트
├── tools/         # 실제 단계별 protocol/artifact 실행 도구
└── verifiers/     # production root verifier와 metadata
```

## 설치

PowerShell에서 새 작업 디렉터리를 만들고 upstream GOVSIM과 이 프로젝트를 위 레이아웃으로 준비합니다. dependency 버전은 임의로 업그레이드하지 마십시오.

```powershell
git clone https://github.com/giorgiopiatti/GovSim.git govsim
git clone <THIS_REPOSITORY_URL> GO
py -3.11 -m venv .venv
& '.\.venv\Scripts\python.exe' -m pip install -r GO\environment\pip_freeze.txt
```

`environment/pip_freeze.txt`는 기존 실험 환경의 전체 freeze이므로 가장 가까운 재현 환경을 만들 때 사용합니다. 설치 충돌이 있더라도 먼저 Python 3.11 계열과 원 GOVSIM 요구사항을 확인하고, 이 파일의 버전을 일괄 업그레이드하지 마십시오.

## Ollama 준비

Ollama를 별도로 설치하고 서버가 실행 중인 상태에서 모델을 준비합니다.

```powershell
ollama pull qwen3:8b
ollama list
```

Ollama model weight와 로컬 Ollama cache는 크기가 크고 재배포 대상이 아니므로 repository에 포함하지 않습니다. 기본 endpoint와 모델 설정은 `configs/base.yaml`에서 확인할 수 있습니다.

## 실행

다음은 현재 존재하는 `GO.runners.run_fishery` entry point와 config만 사용합니다. workspace 루트에서 실행하십시오.

Vanilla smoke:

```powershell
& '.\.venv\Scripts\python.exe' -m GO.runners.run_fishery --config GO/configs/vanilla_smoke.yaml
```

GOVSIM Universalization smoke:

```powershell
& '.\.venv\Scripts\python.exe' -m GO.runners.run_fishery --config GO/configs/universalization_smoke.yaml
```

짧은 1-round 조건은 각각 `GO/configs/vanilla_one_round.yaml`과 `GO/configs/universalization_one_round.yaml`을 같은 `--config` 인자에 지정할 수 있습니다. 실행 결과는 기본적으로 `GO/outputs/<run_id>/`에 기록됩니다.

`tools/`의 production/mutation 명령은 frozen protocol과 기존 artifact 경로를 전제로 하는 단계별 연구 도구입니다. 관련 protocol을 검토하지 않은 상태에서 일반 entry point처럼 실행하지 마십시오.

## 테스트

workspace 루트에서 전체 회귀 테스트를 실행합니다.

```powershell
& '.\.venv\Scripts\python.exe' -m pytest GO/tests -v
```

일부 Ollama integration test와 live smoke는 로컬 Ollama 서버 및 `qwen3:8b`가 필요할 수 있습니다.

## 결과와 산출물

- `outputs/<run_id>/config.yaml`: 실제 해석된 실행 설정
- `outputs/<run_id>/events.jsonl`: LLM, harvest, allocation, round, memory 및 latency event
- `outputs/<run_id>/run_summary.json`: resource trajectory와 실행 요약
- `outputs/<run_id>/log_env.json`: GOVSIM environment log
- `outputs/<run_id>/persona_*/`: associative-memory node 및 embedding artifact
- `outputs/production_evaluations/`, `production_admissions/`, `production_search/`: production 평가·승인·검색 기록
- `protocols/fishery_synthesis_train_*.json`: 버전별 frozen protocol, freeze/equivalence/carry-forward manifest
- `pm/<content-hash>/`: mutation 입력, Critic/Refiner generation 및 validation 기록

`outputs/`와 `pm/`에는 최종 protocol 증빙뿐 아니라 오래된 smoke/diagnostic/intermediate artifact도 섞여 있습니다. 공개본에서 축소하려면 protocol 또는 테스트가 참조하는 파일을 먼저 확인해야 하며, 이 정리 작업에서는 임의 삭제하거나 일괄 ignore하지 않았습니다. 일부 기존 JSON artifact에는 생성 당시의 로컬 절대경로가 provenance로 남아 있습니다.

## GOVSIM attribution

이 프로젝트는 Giorgio Piatti 외의 GOVSIM 코드와 Fishery 시나리오를 기반으로 합니다.

- 원 repository: [giorgiopiatti/GovSim](https://github.com/giorgiopiatti/GovSim)
- 원 논문: [Cooperate or Collapse: Emergence of Sustainable Cooperation in a Society of LLM Agents](https://arxiv.org/abs/2404.16698), NeurIPS 2024

이 작업 사본의 `GO`/`GO1` 디렉터리에는 별도 `LICENSE`가 없습니다. 따라서 이 프로젝트 코드에 임의의 라이선스를 부여하지 않았습니다. 공개 전에 upstream GOVSIM의 실제 라이선스 및 포함/의존 방식과 이 프로젝트 자체 코드에 적용할 라이선스를 확인해야 합니다.

## 현재 상태

Research/experimental code입니다. 재현성 검토와 공개용 artifact 선별은 진행 가능하지만, production service 또는 보안 경계로 간주해서는 안 됩니다.
