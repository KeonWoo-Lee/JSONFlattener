# 파일별 역할과 실행 흐름

## 핵심 소스: src/jsonparser

|파일|주요 함수·모델|하는 일|
|---|---|---|
|__main__.py|main 호출|python -m jsonparser로 실행했을 때 CLI로 진입한다.|
|__init__.py|__version__|패키지 설명과 버전을 정의한다.|
|cli.py|main, build_parser, run_cfg, preview_rows|-cfg 작업 실행과 기존 단계별 명령의 처리 순서를 조립한다. 오류 메시지와 종료 코드도 담당한다.|
|cfg.py|JobConfig, load_cfg|UTF-8 INI .cfg의 입력·출력 경로, 실행 모드, 선택 경로와 SAM 옵션을 읽고 검증한다. 파일 경로는 CFG 위치를 기준으로 해석한다.|
|reader.py|read_records, detect_format|JSON·JSONL에서 입력 레코드를 하나씩 제공한다. 문법 검사, BOM, 숫자 정밀도, records_path의 레코드 경계를 처리한다.|
|analyzer.py|inspect_records|레코드를 순회하며 키 경로, 관찰 자료형, 배열 원소 종류, 누락·null 통계, 예시를 모은다. 입력 형식을 미리 고정하지 않는다.|
|planner.py|make_plan|사용자가 고른 키·오브젝트를 출력 컬럼으로 펼친다. 배열 하나를 발견하면 row_path로 지정하고 그 아래 컬럼을 현재 원소 기준으로 바꾼다.|
|models.py|Column, SamOptions, Plan|계획 파일의 형식을 정의하고 잘못된 옵션, 중복 컬럼명, 유효하지 않은 경로·구분자 등을 거부한다.|
|validation.py|schema_arrays, validate_plan_schema, validate_record|선택 경로가 통과하는 배열의 합집합을 계산한다. 복수·중첩 배열을 거부하고 계획의 행 기준과 실제 입력 구조가 맞는지 검사한다.|
|paths.py|segments, pointer, resolve|JSON Pointer를 경로 조각으로 해석하고 조립하며, 실제 값에 접근한다. 누락을 나타내는 MISSING도 정의한다.|
|engine.py|extract_rows, scalar_text, dumps|계획에 따라 입력을 출력 행으로 변환한다. 배열 원소별로 행을 만들고 부모 컬럼을 반복하며 현재 원소의 컬럼을 함께 읽는다.|
|writer.py|sam_line, write_rows, atomic_text, export_file|행을 VARIABLE SAM 문자열로 바꾼다. 구분자 충돌·이스케이프를 검사하고 임시 파일에 쓴 뒤 성공 시 결과를 공개한다.|
|errors.py|ParserError|입력·추출 문제를 호출자와 사용자에게 전달하는 공통 예외를 정의한다.|

models.py는 **계획 자체의 형식**, validation.py는 **그 계획과 실제 JSON 구조의 관계**를 검사한다.
analyzer.py는 **입력에서 무엇을 관찰했는지**, planner.py는 **사용자 선택을 어떤 출력으로 만들지**를 담당한다.
engine.py가 행을 만들고 writer.py가 그 행을 파일의 바이트 표현으로 바꾼다.

## 명령별 흐름

```text
-cfg job.cfg
  cfg → 작업 검증 → reader + analyzer로 전체 입력 관찰
      → planner로 선택 경로에서 계획 생성 및 검증 (중간 파일 없음)
      → reader로 다시 읽기 → engine → preview 화면 / extract SAM 파일
  MODE=inspect이면 관찰 스키마를 화면 또는 OUTFILE로 출력

inspect
  cli → reader → analyzer → 관찰 스키마 JSON

plan
  관찰 스키마 + 사용자 선택 → planner → validation → 출력 계획 JSON

preview / extract
  계획 → models의 형식 검사
       → reader + analyzer로 전체 입력 다시 관찰
       → validation으로 선택한 배열 구조 사전 검사
       → reader로 입력을 다시 읽기
       → engine으로 출력 행 생성
       → writer로 SAM 표현 생성
```

preview는 일부 출력 행과 SAM 문자열을 화면에 보여 준다.
extract는 전체 행을 임시 SAM에 쓰고 성공 시 결과 파일로 공개한다.
engine도 각 레코드의 배열 구조를 검사하므로 CLI 없이 직접 호출해도 복수 배열을 거부한다.

## 테스트

|파일|검증하는 동작|
|---|---|
|tests/test_reader.py|레코드 경계, 중첩 레코드 경로, 숫자 정밀도, JSON 문법 오류, BOM, JSONL 오류 위치|
|tests/test_selection.py|경로 해석, 전체·표본 구조 탐색, 오브젝트 선택, 상품별 행 생성, 복수·중첩 배열 거부, 누락 정책, 계획 형식|
|tests/test_sam.py|SAM 이스케이프, 구분자 및 경계 충돌, 헤더 없는 출력, 오류 시 기존 파일 보존, 동시 파일 생성 충돌|
|tests/test_cli.py|실제 명령을 연결한 전체 흐름, 상품 6개 → 6행, 표본에서 놓친 복수 배열의 실행 전 차단, 수동 계획 검증|
|tests/test_cfg.py|CFG 단독 실행, 상대 경로, preview 무저장, 모드·옵션 검증, 입력·CFG·기존 출력 보존|

## 프로젝트 설정과 문서

|파일|역할|
|---|---|
|pyproject.toml|Python 버전, 의존 라이브러리, 설치할 패키지, jsonparser 실행 명령, pytest·ruff 설정|
|.gitignore|가상환경·캐시·생성 결과를 Git 추적에서 제외|
|.github/workflows/ci.yml|Ubuntu·Windows에서 설치, 정적 검사, 테스트와 CLI 예제 실행을 수행하도록 정의한 GitHub Actions 설정|
|README.md|설치·사용 명령, 배열 규칙, SAM 규칙과 현재 구현 범위|
|docs/design-review.md|설계 대안, 선택 근거, tshdf와의 책임 비교, 직접 생각하고 추적할 질문|
|docs/file-map.md|현재 문서. 파일의 책임과 연결 관계를 찾기 위한 안내|

## Python 엔진 예제와 생성 결과

|파일|내용|
|---|---|
|examples/orders.json|주문 세 개와 서로 다른 상품 개수·누락·null을 포함한 입력|
|examples/six-products.json|각 주문에 상품 여섯 개를 포함한 입력|
|examples/six-products.cfg|입력·출력·동작 방식·선택 항목을 한 파일로 지정하는 실행 예제|
|examples/columns.json|상품마다 행을 만들며 주문 정보·결제 여부·합계·상품 컬럼을 출력하는 수동 계획|
|examples/item-rows.json|row_path와 record/item 문맥을 설명하는 간단한 상품별 행 계획|
|output/schema.json|orders.json 전체에서 발견한 구조|
|output/selected-plan.json|orders.json에서 id·customer를 선택한 계획|
|output/selected.sam|위 계획을 새 Python 엔진으로 실제 변환한 결과|
|output/item-rows.sam|상품별 행 계획을 새 Python 엔진으로 변환한 결과|
|output/six-products-schema.json|상품 여섯 개 예제에서 발견한 구조|
|output/six-products-plan.json|주문·고객·상품을 선택해 자동으로 생성한 계획|
|output/six-products.sam|새 Python 엔진이 실제 생성한 여섯 행 결과|

output 디렉터리는 실행 결과 보관 장소이며 엔진의 소스 코드가 아니다.

## 원본 tshdf 실행을 준비한 예제

|파일|내용|
|---|---|
|examples/tshdf/orders.json|원본 C++ tshdf에 입력할 주문 한 개·상품 여섯 개 예제|
|examples/tshdf/orders.ini|/items를 출력 포트로 삼고 필요한 업무 컬럼을 선택하는 tshdf 설정|
|examples/tshdf/tshdf.conf|nlohmann JSON 파서를 사용하도록 지정하는 tshdf 설정|
|examples/tshdf/expected.sam|원본 소스를 읽고 작성한 예상값. 실제 tshdf 실행 결과가 아님|
|examples/tshdf/run.sh|Linux에서 tshdf의 구조 분석·INI 생성·시험 실행·변환·예상값 비교를 순서대로 수행|
|examples/tshdf/README.md|실행 방법, 현재 실행 제약, 원본 tshdf의 부모 ID·순번 컬럼 설명|

현재 PC에서는 Linux 실행 환경이 없어 원본 tshdf 변환을 수행하지 못했다.
Python 엔진에서 검증한 결과와 tshdf의 예상 결과는 구별해서 읽어야 한다.

## 처음 읽을 순서

six-products.json과 six-products-plan.json을 나란히 본 뒤,
models → planner → validation → engine → writer 순서로 따라가면
"상품 6개가 어떤 규칙으로 6행이 되는가"를 추적할 수 있다.
그다음 reader와 analyzer에서 입력을 어떻게 읽고 구조를 발견하는지 확인한다.
