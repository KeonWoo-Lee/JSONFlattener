# JSONParser 소스별 동작 설명

기준일: 2026-12-08, Asia/Seoul

이 문서는 현재 파일이 무엇을 입력받고 무엇을 만들어 다음 단계에 넘기는지 설명한다.
설계 목적은 [설계 방향](DESIGN_DIRECTION.md), 구현·검증 내역은
[작업 내역](WORK_LOG_2026-12-08.md)에서 확인한다.
자동 설치 라이브러리·가상환경·캐시 내부 파일은 개발 소스에서 제외한다.

## 1. 먼저 구분할 데이터

|데이터|의미|예|
|---|---|---|
|입력 레코드|Reader가 한 번에 전달하는 JSON 오브젝트|주문 하나|
|관찰 스키마|입력 전체 또는 표본에서 발견한 구조 프로파일|`/items` 배열, `/items/sku` 문자열|
|출력 계획|사용자가 고른 컬럼과 출력 규칙|`row_path=/items`, 상품은 item 문맥|
|출력 행|Engine이 계획에 따라 만든 컬럼명→값 매핑|주문 정보와 현재 상품 하나|
|SAM 행|Writer가 구분자·이스케이프를 적용한 문자열|`101,김개발,SKU-1,1`|

## 2. 핵심 소스 파일 표

모든 파일은 `src/jsonparser/`에 있다.

|파일|주요 함수·클래스|입력 → 출력|책임|
|---|---|---|---|
|[__main__.py](src/jsonparser/__main__.py)|`main()` 호출|`python -m jsonparser` → 종료 코드|패키지 실행 진입점|
|[__init__.py](src/jsonparser/__init__.py)|`__version__`|패키지 import → 설명·버전|패키지 기본 정보|
|[cli.py](src/jsonparser/cli.py)|`build_parser`, `main`, `preview_rows`|명령행 인자 → 단계 호출·화면/파일 출력|사용자 명령과 엔진 연결|
|[cfg.py](src/jsonparser/cfg.py)|`JobConfig`, `load_cfg`|INI .cfg → 검증된 작업 설정|입력·출력 경로, 실행 모드, 선택 경로·SAM 옵션 해석|
|[reader.py](src/jsonparser/reader.py)|`read_records`, `detect_format`|바이너리 파일 → 레코드 iterator|JSON/JSONL 읽기와 레코드 경계|
|[analyzer.py](src/jsonparser/analyzer.py)|`inspect_records`, `_kind`|레코드 iterator → 스키마 dict|경로·타입·배열·통계 관찰|
|[planner.py](src/jsonparser/planner.py)|`make_plan`|스키마·선택 경로 → `Plan`|선택을 출력 컬럼과 행 기준으로 변환|
|[models.py](src/jsonparser/models.py)|`Column`, `SamOptions`, `Plan`|계획 데이터 → 검증된 모델|계획 자체의 형식·제약 정의|
|[validation.py](src/jsonparser/validation.py)|`schema_arrays`, `validate_plan_schema`, `validate_record`|선택·계획·구조 → 통과 또는 오류|배열 수와 계획/입력 관계 검사|
|[paths.py](src/jsonparser/paths.py)|`segments`, `pointer`, `resolve`, `MISSING`|경로/값 → 경로 조각 또는 실제 값|JSON Pointer와 공통 값 탐색|
|[engine.py](src/jsonparser/engine.py)|`extract_rows`, `scalar_text`, `dumps`|레코드·계획 → 출력 행 iterator|원소별 행 생성과 선택값 추출|
|[writer.py](src/jsonparser/writer.py)|`sam_line`, `write_rows`, `atomic_text`, `export_file`|출력 행 → SAM/최종 파일|SAM 표현과 파일 공개|
|[errors.py](src/jsonparser/errors.py)|`ParserError`|오류 원인 → 공통 예외|사용자에게 보여 줄 입력·추출 오류|

## 3. 명령별 실제 호출 흐름

### -cfg 작업.cfg

```text
cfg.load_cfg → 입력·출력·MODE·SELECT 검증 (경로는 CFG 위치 기준)
  → cli.run_cfg → 전체 입력 관찰
  → inspect: 관찰 스키마를 화면 또는 OUTFILE에 출력
  → preview/extract: planner.make_plan으로 계획을 내부 생성·검증
      → reader로 다시 읽기 → engine.extract_rows
      → preview: LIMIT개 행과 SAM 문자열을 화면에 표시 (파일 생성 없음)
      → extract: 전체 SAM을 OUTFILE에 저장
```

CFG에는 INFILE, OUTFILE과 실행 옵션이 들어간다. 기존 `--config` 계획 JSON에는
컬럼 매핑과 행 기준이 들어간다. CFG 실행은 이 계획을 자동 생성하므로 중간 JSON 파일이 필요 없다.
설정 형식과 예제는 [README](README.md#cfg-작업-파일)를 참고한다.

### inspect

```text
cli.main
  → reader.read_records
  → analyzer.inspect_records
  → 입력 형식·records_path 메타데이터 추가
  → cli.save_json
  → 지정 파일 또는 표준 출력
```

기본은 전체 스캔이다. `--sample N`을 주면 N레코드까지 관찰하고 `sample_only=true`로 표시한다.
표본 검사만으로 파일 후반부의 유효성을 보장하지 않는다.

### plan

```text
cli.load_json
  → planner.make_plan
      → 선택 오브젝트의 하위 필드 확장
      → validation.schema_arrays로 배열 조상 합집합 계산
      → 배열이 하나면 row_path와 item 상대 경로 생성
      → models.Plan 생성
      → validation.validate_plan_schema
  → cli.save_json
```

선택 경로가 관찰되지 않았거나 복수 배열이면 계획 저장 전에 오류가 발생한다.

### preview와 extract

```text
계획 JSON → models.Plan.model_validate
  → reader + analyzer: 전체 구조 재관찰
  → validation.validate_plan_schema: 실행 전 검사
  → 파일 위치를 처음으로 되돌림
  → reader.read_records
  → engine.extract_rows
      → validation.validate_record
      → 현재 레코드/현재 원소에서 컬럼 읽기
  → preview: 일부 행과 SAM 문자열을 화면에 표시
  → extract: writer.export_file로 전체 행 저장
```

미리보기도 전체 구조를 사전 검사하지만 실제 행 생성·SAM 값 검사는 지정한 일부 행에만 수행한다.
전체 행의 구분자 충돌까지 검사하려면 추출을 끝까지 수행해야 한다.

## 4. 파일별 내부 동작

### cli.py — 실행 순서 조립

- `build_parser`: argparse로 네 하위 명령과 옵션을 정의한다.
- `load_json`: 스키마·계획 파일을 읽는다.
- `save_json`: JSON을 UTF-8 파일 또는 표준 출력으로 내보낸다.
- `different_files`: 입력·설정과 출력의 같은 경로 사용을 차단한다.
- `preview_rows`: 행 수를 제한하고 행 데이터 및 `sam_preview`를 구성한다.
- `main`: 입력 형식 선택, 계획 검사, 전체 사전 검사, 실제 변환을 연결한다.

정상 종료는 0, 처리 가능한 입력·설정·파일 오류는 2, 사용자 중단은 130이다.
필수 하위 명령 누락 같은 인자 오류는 argparse가 Usage와 함께 종료 코드 2로 처리한다.

### reader.py — 파일을 레코드 스트림으로 전환

- JSON은 ijson 이벤트를 읽어 필요한 레코드 하나를 Python 오브젝트로 조립한다.
- `_records`는 `records_path`를 따라가거나 최상위 배열의 각 원소를 전달한다.
- `_subtree`는 서브트리를 조립하거나, 조립하지 않고 이벤트만 소비한다.
- `_object`는 입력 레코드가 오브젝트인지 확인한다.
- JSONL은 비어 있지 않은 각 줄을 별도의 오브젝트로 읽는다.
- UTF-8 BOM과 숫자 정밀도를 처리하고, 문법·문자 인코딩 오류를 `ParserError`로 전달한다.

파일 전체가 아닌 레코드 단위로 처리한다. 선택 레코드 하나는 메모리에 구성한다.
정상적인 전체 iterator 소비가 끝나야 문서 뒤쪽까지의 검증도 완료된다.

### analyzer.py — 사실 관찰

`visit`가 필드 경로를 방문하고 `array_children`이 배열 원소의 구조를 누적한다.
오브젝트 배열 내부 필드는 같은 논리 경로로 합산한다.

|출력 필드|의미|
|---|---|
|`types`|해당 경로에서 관찰한 자료형 집합|
|`records_present`|해당 경로가 있었던 입력 레코드 수|
|`values_seen`|값을 관찰한 횟수, 배열 안에서는 한 레코드에 여러 번 가능|
|`null_values`|명시적인 null 관찰 횟수|
|`max_utf8_bytes`|관찰한 스칼라 값의 최대 UTF-8 바이트 길이|
|`examples`|최대 세 개의 축약 예시|
|`through_array`|해당 필드까지 오는 경로에서 배열을 통과했는지|
|`array_item_types`|배열 원소에서 관찰한 종류|

누락 횟수 자체를 별도 필드로 저장하지는 않는다.
`records_present`와 레코드 수로 레코드 단위 미등장을 판단하며, 원소별 누락 횟수와는 다르다.

### planner.py — 사용자 선택을 계획으로 전환

1. 관찰 스키마를 경로별로 조회할 수 있게 만든다.
2. 선택한 오브젝트·배열의 하위 필드를 확장하고 중복 선택을 제거한다.
3. 배열 조상을 포함한 집합을 계산하고 복수 배열을 거부한다.
4. 배열 내부 컬럼은 `source=item`으로, 외부 컬럼은 `source=record`로 지정한다.
5. 출력 이름을 만들고 이름 충돌에는 숫자 접미사를 붙인다.
6. `Plan`을 생성하고 관찰 구조와의 관계를 다시 검사한다.

예를 들어 `/items/sku`는 `row_path=/items`, `source=item`, `path=/sku`로 바뀐다.
이 파일은 실제 SAM을 쓰지 않는다.

### models.py — 출력 계획의 계약

|모델|정의하는 정보|주요 검사|
|---|---|---|
|`Column`|이름, 경로, record/item 문맥|빈 이름·제어문자·잘못된 JSON Pointer|
|`SamOptions`|VARIABLE 형식, 구분자|빈 구분자, 길이, NUL·CR·LF|
|`Plan`|컬럼, 입력 형식, records_path, row_path, 누락 정책, SAM|빈/중복 컬럼, item에 필요한 row_path, 잘못된 문맥|

알 수 없는 설정 키를 거부하고 엄격한 형식 검사를 사용한다.
모델 검사는 실제 JSON을 읽지 않으므로 데이터의 배열 개수 확인은 validation이 맡는다.

### validation.py — 선택한 구조가 허용되는지 검사

|함수|동작|
|---|---|
|`selected_paths`|item 상대 경로를 포함한 컬럼을 원본 레코드 기준 절대 경로로 해석|
|`schema_arrays`|선택 경로의 배열 조상을 수집하고 익명 배열 중첩도 확인|
|`require_single_array`|배열 경로가 둘 이상이면 경로를 포함한 오류 발생|
|`_check_binding`|발견한 배열과 계획의 row_path가 일치하는지 검사|
|`validate_plan_schema`|전체 관찰 스키마에 대해 배열·행 기준·스칼라 컬럼 관계 검사|
|`validate_record`|각 레코드에서 실제 선택 경로를 따라가며 배열 제한 검사|

선택하지 않은 배열은 검사 경로에 포함하지 않는다.
같은 배열의 sku와 quantity는 배열 하나를 공유한다.
직접 엔진 호출의 검사는 현재 레코드에 대한 검사이며, CLI의 전체 사전 검사와 범위가 다르다.

### paths.py — 공통 경로 연산

- `segments`: `/a~1b/~0`를 `("a/b", "~")` 같은 조각으로 변환한다.
- `pointer`: 조각을 JSON Pointer 문자열로 다시 만든다.
- `resolve`: dict 키 또는 list 인덱스를 따라가 값을 찾는다.
- `MISSING`: JSON의 null과 구별되는 누락 표시 객체다.

list 인덱스 탐색 기능이 있어도 출력에서 추가 배열을 인덱스로 우회하는 것은 validation이 차단한다.
빈 문자열은 현재 값, `/`는 이름이 빈 문자열인 키를 뜻한다.

### engine.py — 행 생성

`extract_rows`는 레코드를 받고 `yield`로 행을 하나씩 전달하는 generator다.
출력 파일 경로를 알거나 직접 파일을 열지 않는다.

```text
원본 record 하나 고정
  → row_path가 없으면 record당 한 행
  → row_path가 있으면 배열의 item 순회
      → source=record: 원본 주문에서 읽기
      → source=item: 현재 상품에서 읽기
      → 한 행 완성 후 다음 item
```

`scalar_text`는 SAM에 넣을 스칼라를 문자열로 만들고 null·누락은 빈 문자열로 표현한다.
`dumps`는 Decimal을 다룰 수 있는 JSON 문자열 변환에 사용된다.
오브젝트·배열을 스칼라 컬럼으로 묵시 변환하지 않는다.

### writer.py — SAM 표현과 저장

- `sam_line`: 값의 역슬래시·LF·CR을 이스케이프하고 구분자 충돌을 검사한다.
- `write_rows`: 계획의 컬럼 순서로 값을 모아 헤더 없는 SAM 행을 기록한다.
- `atomic_text`: 결과 경로 옆에 임시 파일을 만들고 쓰기 성공 후 공개한다.
- `export_file`: 행 iterator와 계획을 받아 실제 SAM 파일 저장을 연결한다.

기존 출력은 기본 거부한다. 새 출력 공개는 하드 링크로 동시 생성 충돌을 피한다.
덮어쓰기 지정 시에는 파일 교체를 사용한다. 임시 파일은 정상 완료·실패 시 정리한다.
파일시스템의 하드 링크 지원과 파일 접근 권한은 실행 환경의 조건이다.

### errors.py와 실행 진입 파일

`ParserError`는 ValueError를 상속한 사용자 표시용 오류다.
엔진은 레코드 번호와 컬럼 정보를 덧붙일 수 있으며 CLI가 오류 메시지와 종료 코드로 바꾼다.
`__main__.py`는 CLI 함수를 호출하고 반환값을 프로세스 종료 코드로 전달한다.
`__init__.py`는 설명과 현재 버전 0.1.0을 정의한다.

## 5. 테스트별 동작 구분

|파일|검증 대상|중요한 확인|
|---|---|---|
|[test_reader.py](tests/test_reader.py)|입력 파싱·경계|중첩 레코드 경로, BOM, JSONL 오류 줄, 소수·큰 정수, 잘못된 뒤쪽 문법|
|[test_selection.py](tests/test_selection.py)|분석·계획·행 생성·검증|늦게 등장한 키, null/누락, 같은 배열의 필드 묶음, 6행, 형제·중첩 배열 거부|
|[test_sam.py](tests/test_sam.py)|문자열 출력·파일 저장|이스케이프, 다문자 경계 충돌, 수치 표현, 기존 파일 보존, 동시 생성|
|[test_cli.py](tests/test_cli.py)|사용자 명령 전체 흐름|inspect→plan→extract, 표본 누락 구조 사전 차단, 수동 계획 우회 차단|

## 6. 설정과 기존 문서

|파일|동작/목적|
|---|---|
|[pyproject.toml](pyproject.toml)|프로젝트 메타데이터, Hatchling 빌드, 실행·dev 의존성, CLI 진입점, 검사 설정|
|[.gitignore](.gitignore)|가상환경·캐시·출력·tshdf 실행 결과 등을 Git에서 제외|
|[ci.yml](.github/workflows/ci.yml)|Ubuntu/Windows × Python 3.11~3.13의 설치·테스트·정적 검사·CLI 예제 작업 정의|
|[README.md](README.md)|설치·실행과 지원 범위의 기본 안내|
|[design-review.md](docs/design-review.md)|대안 비교, 결정 근거, 생각해 볼 실습|
|[file-map.md](docs/file-map.md)|기존의 간단한 파일 지도|
|[DESIGN_DIRECTION.md](DESIGN_DIRECTION.md)|사용자 목표와 확정 정책, 미결정 항목|
|[WORK_LOG_2026-12-08.md](WORK_LOG_2026-12-08.md)|작업과 검증 상태의 날짜별 기록|
|[SOURCE_GUIDE.md](SOURCE_GUIDE.md)|현재 문서, 소스 입출력과 호출 흐름|

`[build-system].requires`는 패키지를 만드는 데 필요한 도구이고,
`[project].dependencies`는 설치한 프로그램의 실행 의존성이다.
현재 dev는 `[project.optional-dependencies]`의 추가 의존성 이름이다.

## 7. Python 예제와 생성 결과

|파일|분류|내용|
|---|---|---|
|[orders.json](examples/orders.json)|입력|주문 세 개, 상품 수 차이, 누락·null·태그|
|[six-products.json](examples/six-products.json)|입력|주문 하나와 상품 여섯 개|
|[columns.json](examples/columns.json)|수동 계획|주문·고객·결제·합계·상품 컬럼|
|[item-rows.json](examples/item-rows.json)|수동 계획|원본 주문과 현재 상품의 문맥을 설명하는 간단한 계획|
|[schema.json](output/schema.json)|관찰 결과|일반 주문 입력의 스키마|
|[selected-plan.json](output/selected-plan.json)|자동 계획|주문 id와 고객 선택|
|[selected.sam](output/selected.sam)|실제 Python 출력|상품을 선택하지 않은 레코드 단위 SAM|
|[item-rows.sam](output/item-rows.sam)|실제 Python 출력|상품 원소별 SAM|
|[six-products-schema.json](output/six-products-schema.json)|관찰 결과|상품 여섯 개 입력의 스키마|
|[six-products-plan.json](output/six-products-plan.json)|자동 계획|주문·고객·상품의 선택 계획|
|[six-products.sam](output/six-products.sam)|실제 Python 출력|상품 여섯 개에 대한 여섯 행|
|[tshdf-runtime-check.json](output/tshdf-runtime-check.json)|환경 확인 기록|원본 바이너리의 Windows 실행 실패와 WSL 부재 기록|

## 8. 원본 tshdf 실행 준비 파일

이 파일들은 Python 엔진 실행에 필요한 소스가 아니라 원본 엔진과 비교하기 위한 별도 예제다.

|파일|역할|
|---|---|
|[orders.json](examples/tshdf/orders.json)|원본 tshdf에 넣을 상품 여섯 개 입력|
|[orders.ini](examples/tshdf/orders.ini)|상품 포트·업무 컬럼·VARIABLE SAM 지정|
|[tshdf.conf](examples/tshdf/tshdf.conf)|예제의 JSON 파서를 nlohmann으로 선택|
|[expected.sam](examples/tshdf/expected.sam)|소스에서 추론한 예상값, 실제 실행 결과는 아님|
|[run.sh](examples/tshdf/run.sh)|Linux에서 분석·INI 생성·시험 실행·변환·예상값 비교|
|[README.md](examples/tshdf/README.md)|실행 방법과 부모 ID·순번, 현재 미실행 상태 설명|

원본 자식 포트는 예상 출력에 `__parent_id`, `__seq`를 붙인다.
Python 엔진의 업무 컬럼만 있는 SAM과 전체 바이트가 바로 같다고 가정하지 않는다.

## 9. 변경할 요구에 따라 찾아갈 파일

|바꾸려는 동작|먼저 살펴볼 파일|
|---|---|
|새 CLI 옵션·Usage|cli.py|
|다른 입력 형식·레코드 경계|reader.py|
|스키마 통계 추가|analyzer.py|
|오브젝트 선택 확장·컬럼 이름|planner.py|
|계획 옵션·형식 제약|models.py|
|복수 배열 허용 범위·검사 정책|validation.py|
|빈 배열의 행 생성 정책|engine.py, validation.py|
|SAM 구분자·이스케이프|writer.py, models.py|
|기본/개발 의존성·실행 명령 등록|pyproject.toml|

## 10. 직접 추적할 학습 순서

1. six-products.json과 six-products-plan.json을 나란히 놓는다.
2. models.py에서 `row_path`, `source`, `path`의 의미를 확인한다.
3. engine.py에서 record가 유지되고 item만 여섯 번 바뀌는 지점을 찾는다.
4. writer.py에서 행이 헤더 없는 SAM 문자열로 바뀌는 지점을 찾는다.
5. planner.py에서 그 계획을 자동으로 만드는 순서를 따라간다.
6. validation.py에 선택 경로 두 개를 손으로 넣고 배열 합집합을 예상한다.
7. reader.py와 analyzer.py에서 관찰 스키마가 만들어지는 과정을 확인한다.
8. 마지막으로 cli.py에서 각 명령이 위 기능을 어떻게 조립하는지 읽는다.

검토 질문: 실행 인터페이스가 React로 바뀌어도 재사용할 코드는 무엇이며,
파일·명령행 입력 대신 API 요청을 받기 위해 바뀌어야 할 부분은 어디인가?
