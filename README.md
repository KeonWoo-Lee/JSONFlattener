# JSONParser — JSON 구조 탐색과 SAM 추출 엔진

고정된 입력 스키마를 요구하지 않고, 실제 JSON에서 관찰한 구조를 사용자가 확인한 뒤
선택한 키·오브젝트만 VARIABLE SAM 파일로 출력하는 학습용 프로젝트입니다.
`TeraStream/back/tshdf`의 읽기·구조 분석·평탄화·쓰기 분리를 참고했습니다.
TeraStream 소스를 이 프로젝트에 복사하거나 수정하지 않았습니다.

현재 단계는 **CFG 파일 하나로 구조 탐색·컬럼 선택·SAM 변환을 실행하는 CLI**입니다.
웹 API·React 화면은 이 엔진의 동작과 설계를 함께 검토한 다음 단계입니다.

## 실행

Python 3.11 이상이 필요합니다. Windows PowerShell에서 프로젝트 폴더를 연 뒤
처음 한 번 설치합니다.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

이후에는 **`-cfg` 인자로 작업 파일 하나만** 전달합니다. 가상환경 활성화는 필요 없습니다.

```powershell
.\.venv\Scripts\python.exe -m jsonparser -cfg .\examples\six-products.cfg
```

현재 사용하는 `python`에 프로젝트를 설치했다면 `python -m jsonparser -cfg .\examples\six-products.cfg`도 됩니다.

### CFG 작업 파일

[examples/six-products.cfg](examples/six-products.cfg)를 복사해서 사용하세요.
확장자는 `.cfg`, 내용은 UTF-8 INI 형식입니다. 별도의 스키마·계획 JSON은 필요 없습니다.

#### 1. 파일 만들기

프로젝트 루트의 PowerShell에서 기존 예제를 복사하고 편집기로 여세요.

```powershell
Copy-Item .\examples\six-products.cfg .\examples\my-job.cfg
notepad .\examples\my-job.cfg
```

새로 만들 때도 일반 텍스트 파일로 작성한 뒤 **UTF-8 인코딩**, **`.cfg` 확장자**로 저장하면 됩니다.
메모장에서는 파일 형식을 `모든 파일`로 선택해 `my-job.cfg.txt`로 저장되지 않도록 합니다.

#### 2. 기본 내용 작성하기

다음은 `examples/my-job.cfg`에 넣을 수 있는 전체 예시입니다.
입력은 같은 폴더의 `six-products.json`, 출력은 프로젝트 루트의 `output/my-job.sam`입니다.

```ini
[JOB]
INFILE = six-products.json
OUTFILE = ../output/my-job.sam
MODE = extract
SELECT =
    /id
    /customer
    /items
OVERWRITE = false
LIMIT = 10

[SAM]
RECORD_TYPE = VARIABLE
DELIMITER = ,
```

`/id`는 주문번호, `/customer`는 고객 오브젝트의 하위 필드, `/items`는 상품 배열의
하위 필드를 선택합니다. 상품마다 한 행을 만들고 주문번호·고객 정보는 각 행에 반복합니다.

#### 3. 생성한 CFG 실행하기

```powershell
.\.venv\Scripts\python.exe -m jsonparser -cfg .\examples\my-job.cfg
```

위 예시는 `OVERWRITE = false`이므로 최초 실행 시 결과를 저장하고, 동일한 결과 파일이 있으면
중단합니다. 재실행해서 교체하려면 해당 값을 `true`로 바꾸세요.

#### 작성 문법과 경로 규칙

- `[JOB]` 섹션은 필수입니다. `[SAM]`은 생략하면 `VARIABLE` 형식과 쉼표 구분자를 사용합니다.
- 각 설정은 `이름 = 값`으로 적습니다. `[JOB]`, `[SAM]` 이외의 섹션과 등록되지 않은 옵션,
  같은 섹션의 중복 옵션은 오류입니다. `[DEFAULT]`에 설정값을 적는 방식은 지원하지 않습니다.
- 옵션 이름은 대소문자를 구분하지 않지만 섹션 이름은 대문자로 적습니다.
  모드·형식 값은 `extract`, `preview`, `inspect`, `auto`, `json`, `jsonl`, `VARIABLE`처럼
  아래 표의 표기를 그대로 사용합니다.
- `SELECT =` 다음 줄부터 **공백으로 들여써서 경로 하나씩** 적습니다. 쉼표로 여러 경로를
  나열하지 않습니다. 특정 필드만 원하면 `/customer/name`, `/items/sku`처럼 끝까지 지정합니다.
  오브젝트 전체 선택 시 그 안의 컬럼 순서는 입력에서 처음 관찰된 순서를 따릅니다.
- 선택 경로는 JSON Pointer입니다. `/items/sku`에서 배열 인덱스나 `[*]`는 쓰지 않습니다.
  키 이름에 `/`가 있으면 `~1`, `~`가 있으면 `~0`으로 적습니다. `/`는 전체 선택이 아니라
  이름이 빈 문자열인 키를 뜻합니다. 빈 SELECT는 extract·preview에서 허용하지 않습니다.
- 파일 경로는 CFG 파일이 있는 폴더를 기준으로 해석합니다. 예를 들어 `examples/my-job.cfg`의
  `../output/my-job.sam`은 프로젝트 루트의 `output/my-job.sam`입니다.
  절대 경로는 `INFILE = C:\Data Files\orders.json`처럼 **따옴표 없이** 적습니다.
  경로의 환경 변수나 `~`는 자동 확장하지 않으므로 실제 경로를 적습니다.
- `;` 또는 `#`로 시작하는 **별도 줄**에 주석을 적습니다. `MODE = extract ; 저장`처럼
  설정값 뒤에 주석을 붙이면 주석까지 값으로 읽으므로 사용하지 않습니다.
- `DELIMITER = ,`나 `DELIMITER = |`처럼 구분자 자체를 적습니다. 따옴표를 붙이거나
  `\t` 같은 이스케이프 표기를 적으면 그 문자들이 그대로 구분자에 포함됩니다.

#### 설정 항목

|설정|의미|기본값|
|---|---|---|
|`[JOB] INFILE`|실제 처리할 JSON/JSONL 파일|필수|
|`OUTFILE`|SAM 결과 경로. inspect에서는 관찰 스키마 JSON 경로|extract에서 필수|
|`MODE`|`extract`: 전체 SAM 저장, `preview`: 화면 확인, `inspect`: 구조 분석|`extract`|
|`SELECT`|한 줄에 하나씩, 들여쓴 JSON Pointer. 적은 순서대로 컬럼 구성|extract·preview에서 필수|
|`INPUT_FORMAT`|`auto`, `json`, `jsonl`|`auto`|
|`RECORDS_PATH`|감싸진 입력의 레코드 경로. 예: `/payload/orders`|빈 값(최상위)|
|`MISSING`|`null`: 누락 값을 빈 필드로, `error`: 누락 오류|`null`|
|`OVERWRITE`|`true`이면 기존 OUTFILE을 교체|`false`|
|`LIMIT`|preview에서 보여 줄 최대 출력 행 수. 1 이상 정수|`10`|
|`[SAM] RECORD_TYPE`|현재는 `VARIABLE`만 지원|`VARIABLE`|
|`DELIMITER`|SAM 필드 구분자|`,`|

- 파일 경로는 **실행 위치가 아닌 CFG 파일이 있는 폴더 기준**입니다. 절대 경로도 가능합니다.
  경로에 공백이 있어도 값에 따옴표를 붙이지 않습니다. Windows 경로의 역슬래시도 그대로 적습니다.
- `[JOB]`, `[SAM]` 섹션 이름은 대문자, 옵션 이름은 대소문자 모두 가능합니다.
  MODE 등의 값은 표의 표기를 사용하세요. 주석은 `;` 또는 `#`로 시작하는 별도 줄에 적습니다.
- 선택한 오브젝트는 관찰한 하위 필드로 펼치고, 배열 하나는 원소별 행으로 만듭니다.
  복수·중첩 선택 배열은 기존과 동일하게 거부합니다.
- extract/preview는 입력 전체를 관찰하고 계획을 내부에서 만든 뒤 실행합니다.
  스키마 JSON이나 계획 JSON을 중간 파일로 저장하지 않습니다.
- extract/inspect는 출력 부모 폴더가 없으면 생성합니다. 입력과 CFG 파일을 OUTFILE로 지정할 수 없습니다.

#### 용도별 CFG 예시

**필요한 필드만 미리 확인하기** — 다음 내용을 `examples/preview.cfg`로 저장합니다.
상품 오브젝트 전체 대신 `sku`만 선택하고, 평탄화한 결과의 앞 3행을 화면에 표시합니다.
OUTFILE과 SAM 설정은 생략할 수 있습니다.

```ini
[JOB]
INFILE = six-products.json
MODE = preview
SELECT =
    /id
    /customer/name
    /items/sku
LIMIT = 3
```

```powershell
.\.venv\Scripts\python.exe -m jsonparser -cfg .\examples\preview.cfg
```

**사용 가능한 키·배열 구조 확인하기** — 다음 내용을 `examples/inspect.cfg`로 저장합니다.
SELECT 없이 전체 구조를 분석해 `output/observed-schema.json`에 저장합니다.
OUTFILE 줄을 생략하면 파일을 만들지 않고 터미널에 표시합니다.

```ini
[JOB]
INFILE = six-products.json
MODE = inspect
OUTFILE = ../output/observed-schema.json
OVERWRITE = false
```

```powershell
.\.venv\Scripts\python.exe -m jsonparser -cfg .\examples\inspect.cfg
```

**레코드가 다른 오브젝트 안에 감싸진 JSON 처리하기** — 입력 `examples/wrapped.json`이
다음 구조라면 `RECORDS_PATH`로 주문 배열의 위치를 지정합니다.

```json
{"payload":{"orders":[{"id":101,"items":[{"sku":"A"},{"sku":"B"}]}]}}
```

다음 내용을 `examples/wrapped.cfg`로 저장합니다. `/id`, `/items/sku`는
`/payload/orders`의 각 주문을 기준으로 한 선택 경로입니다.

```ini
[JOB]
INFILE = wrapped.json
OUTFILE = ../output/wrapped.sam
MODE = extract
INPUT_FORMAT = json
RECORDS_PATH = /payload/orders
SELECT =
    /id
    /items/sku
OVERWRITE = false

[SAM]
DELIMITER = |
```

```powershell
.\.venv\Scripts\python.exe -m jsonparser -cfg .\examples\wrapped.cfg
```

출력은 헤더 없는 `101|A`, `101|B` 두 행입니다. JSONL 입력은 `INPUT_FORMAT = jsonl`로
지정할 수 있지만, JSONL에서는 `RECORDS_PATH`를 사용할 수 없습니다.

### preview는 어떤 파일을 만드는가?

**preview는 파일을 만들지 않습니다.** CFG의 `MODE = preview`로 바꿔서 같은 명령으로 실행하면,
선택된 컬럼(`columns`), 일부 행(`rows`), 실제 SAM 문자열(`sam_preview`)을 터미널에 표시합니다.
`OUTFILE`을 적어 두어도 preview에서는 쓰거나 덮어쓰지 않습니다. `LIMIT`은 입력 레코드 수가 아닌
평탄화된 출력 행 수의 제한입니다. 전체 문법·배열 구조는 검사하지만 모든 행의 값까지 변환하는 것은 아닙니다.

`MODE = extract`로 실행해야 전체 결과가 OUTFILE에 저장됩니다. 기존 파일이 있으면
기본적으로 중단하므로, 같은 결과를 다시 생성하려면 CFG에서 `OVERWRITE = true`로 변경하세요.
제공한 `six-products.cfg` 예제는 반복 실행할 수 있도록 `OVERWRITE = true`를 명시했습니다.

`MODE = inspect`는 SELECT 없이 구조만 분석하며 OUTFILE을 생략하면 터미널에 표시합니다.
이 모드에서 OUTFILE을 지정하면 SAM이 아닌 관찰 스키마 JSON이 저장됩니다.

### 기존 단계별 명령 (고급 사용)

기존 `inspect`, `plan`, `preview`, `extract` 명령도 지원합니다.
여기서 `--config`는 **출력 컬럼 매핑·배열 행 기준·SAM 규칙을 담은 계획 JSON**입니다.
실행 작업 전체를 정의하는 새 `-cfg` 파일과는 역할과 형식이 다릅니다.

Linux에서 설치하고 단계별로 실행하려면:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'

# 1. 전체 파일에서 경로·자료형·배열 구조 관찰
python -m jsonparser inspect examples/orders.json -o output-schema.json

# 2. id 키와 customer 오브젝트를 선택
python -m jsonparser plan output-schema.json --select /id --select /customer -o output-plan.json

# 3. 선택한 컬럼과 실제 SAM 문자열 확인
python -m jsonparser preview examples/orders.json --config output-plan.json

# 4. 전체 파일을 검증하면서 선택한 컬럼만 SAM으로 출력
python -m jsonparser extract examples/orders.json --config output-plan.json -o orders.sam
```

Windows PowerShell에서는 `py -3 -m venv .venv`로 환경을 만들고
`.\.venv\Scripts\Activate.ps1`로 활성화합니다. 활성화 없이
`.\.venv\Scripts\python.exe -m jsonparser ...`로 실행해도 됩니다.

위 단계별 명령에서 id와 customer를 선택한 결과는 다음과 같습니다. 헤더는 기록하지 않습니다.

```text
101,김개발,서울
102,이데이터,
103,박리눅스,
```

`/customer` 선택은 관찰한 `/customer/name`, `/customer/city`를 각각 컬럼으로 펼칩니다.
선택하지 않은 `paid`, `total`, `tags`, `items`는 결과 컬럼에 포함하지 않습니다.
컬럼 순서는 선택 순서와 원본에서 경로가 처음 관찰된 순서로 결정됩니다.
실행 후에도 확인 가능한 `output-plan.json`이 컬럼 순서와 출력 규칙을 담고 있습니다.

## 배열과 레코드 경계

선택 경로가 배열 하나를 통과하면 원소마다 한 행을 만듭니다. 주문에 상품이 6개라면
주문 컬럼은 같은 값으로 반복하고 상품 컬럼만 달라지는 6행을 출력합니다.
같은 배열의 `sku`, `quantity`는 현재 원소에서 함께 읽으며 서로 교차 결합하지 않습니다.

```bash
# tags 원소마다 한 행. items는 선택하지 않았으므로 출력하지 않음
python -m jsonparser plan output-schema.json --select /id --select /tags -o tags-plan.json

# items 원소마다 한 행. 내부 필드를 컬럼으로 펼치고 주문 id를 반복
python -m jsonparser plan output-schema.json --select /id --select /items -o items-plan.json

# 자동으로 생성한 행 단위와 컬럼 매핑을 확인
python -m jsonparser preview examples/orders.json --config items-plan.json
```

상품별 행 설정은 다음과 같습니다. `record`는 원본 주문, `item`은 현재 상품을 가리킵니다.
계획 생성기가 선택 경로에서 `/items`를 발견하면 이 매핑을 자동으로 만듭니다.

```json
{
  "row_path": "/items",
  "columns": [
    {"name": "order_id", "path": "/id", "source": "record"},
    {"name": "sku", "path": "/sku", "source": "item"}
  ]
}
```

선택에 필요한 **서로 다른 배열 경로는 하나만 허용**합니다.

|선택 경로|처리|
|---|---|
|`/id`, `/items/sku`, `/items/quantity`|`/items` 하나를 펼침|
|`/items/sku`, `/payments/method`|형제 배열 두 개: 오류|
|`/items/sku`, `/items/options/name`|부모·자식 배열 두 단계: 오류|
|`/items/sku`만 선택, options와 payments는 선택 안 함|허용|

오브젝트를 통째로 선택하면 하위 필드까지 포함하므로 내부의 배열도 검사합니다.
배열 원소가 또 배열인 `[[1, 2]]`도 두 단계로 보고 거부합니다.
배열이 비어 있거나 원소가 하나여도, 서로 다른 레코드에만 등장해도 이 구조 규칙을 적용합니다.
입력 레코드를 구분하는 최상위 배열은 이 수에 포함하지 않습니다.

`plan`에서 충돌을 발견하면 계획 파일을 쓰지 않습니다.
`preview`와 `extract`도 전체 파일을 사전 검사한 뒤 진행하므로,
표본에서 놓친 후반부 배열이나 수동 계획의 복수 배열은 SAM 임시 파일 생성 전에 오류가 납니다.
변환 엔진을 직접 호출하는 경우에도 레코드별로 같은 배열 제한을 검사합니다.

기본적으로 JSON 최상위 배열의 원소 하나 또는 최상위 오브젝트 하나가 입력 레코드입니다.
`{"payload":{"orders":[...]}}`처럼 감싸져 있다면
`inspect input.json --records-path /payload/orders`를 사용합니다. 생성한 계획에도 이 경로가 들어갑니다.
`.jsonl`, `.ndjson`은 줄마다 오브젝트 하나로 읽습니다. 확장자가 다르면 `--input-format jsonl`을 줍니다.
분석한 입력 형식은 생성한 계획에도 저장되며, 변환 시 명시한 옵션으로 바꿀 수 있습니다.

경로는 JSON Pointer 문법입니다. `/a~1b`는 이름이 `a/b`인 키, `/a~0b`는 `a~b`인 키입니다.
빈 문자열 `""`이 루트이고 `/`는 이름이 빈 문자열인 키입니다. 이 점은 tshdf의 `/` 루트와 다릅니다.
사용자는 `/items/sku`를 선택하면 됩니다. 생성기는 `row_path: "/items"`와
`source: "item", path: "/sku"`로 바꿉니다. 출력 컬럼에서 인덱스를 지정해
추가 배열 접근을 우회하는 것도 허용하지 않습니다. `records_path`는 배열 인덱스를 지원합니다.

## 스키마의 의미

`inspect`의 출력은 **관찰한 구조 프로파일**입니다. JSON Schema 표준 문서나 미래 데이터의 계약은 아닙니다.
전체 스캔이 기본이며 `--sample 100`을 명시하면 앞의 100레코드만 관찰합니다.
표본 결과에는 `sample_only: true`가 기록되며, 표본 분석만으로 뒷부분 문법·구조를 보장하지 않습니다.
미리보기는 전체 문법·배열 구조를 사전 검사한 뒤 일부 행만 만들어 봅니다.
후반부의 값별 SAM 구분자 충돌까지 확인하려면 `extract`가 전체 행을 처리해야 합니다.

각 경로에 관찰한 `types`, 그 경로가 있었던 `records_present`, 값 관찰 횟수 `values_seen`,
`null_values`, 스칼라 최대 UTF-8 길이 `max_utf8_bytes`, 예시, 배열 통과 여부,
배열 원소의 `array_item_types`가 담깁니다. 배열 안 필드는 한 레코드에서 여러 번 등장할 수 있습니다.
따라서 `values_seen`과 `records_present`는 다릅니다.

뒤에서 처음 등장하는 키도 전체 스캔에서는 모읍니다. 선택 계획이 만들어진 후의 컬럼은 고정됩니다.
원본을 수정했다면 다시 구조를 탐색하고 계획을 검토하세요.

## SAM 규칙과 현재 범위

- UTF-8, VARIABLE 형식, 기본 구분자 `,`, LF로 끝나는 헤더 없는 행을 출력합니다.
- 컬럼은 계획에 지정한 순서대로 기록합니다. null과 누락 값은 빈 필드입니다.
  `--missing error`는 누락을 오류로 처리하지만 명시적 null은 허용합니다.
- 값의 역슬래시·LF·CR은 각각 `\\`, `\n`, `\r`로 이스케이프합니다.
- 값이 출력 구분자를 포함하거나 다문자 구분자 경계에서 모호해지면 실패합니다.
  CSV 인용 규칙은 사용하지 않습니다. `tshdf/SamWriter.cpp`의 규칙을 참고했습니다.
- `row_path`는 한 배열을 상품별 행으로 펼칩니다. 빈 배열·누락·null은 기본적으로 0행입니다.
  원소 자체가 null인 경우에는 한 행을 만들며 해당 원소의 컬럼을 빈 값으로 씁니다.
  두 번째 선택 배열이 발견되면 중첩 여부와 관계없이 실행 전에 오류로 처리합니다.
- 수치는 `Decimal` 기반으로 읽어 불필요한 이진 부동소수점 반올림을 피합니다.
  숫자의 원래 표기법까지 보존하는 것은 아닙니다. SAM 자체에는 자료형 메타데이터가 없습니다.
- 출력은 임시 파일에 쓴 뒤 성공 시 공개합니다. 기존 파일은 기본적으로 거부하며 `--overwrite`로 교체합니다.
  오류가 나면 임시 파일을 제거합니다. 기본 공개 방식은 같은 파일시스템의 하드 링크를 사용합니다.
- 기본 키·부모 ID 생성, 여러 SAM 파일로 포트 분리, FFD 생성, FIXED SAM,
  원본 C++ 실행 파일과의 완전한 호환은 현재 범위에 포함하지 않습니다.
- 입력 레코드는 오브젝트여야 합니다. 루트 스칼라·스칼라 레코드 배열은 현재 지원하지 않습니다.
  JSON 중복 키는 입력 계약에서 제외합니다. 같은 오브젝트의 중복 키를 보존하거나 검증하는 기능은 없습니다.
  매우 깊은 구조는 Python 재귀 깊이의 제한을 받습니다.

배열 처리 방식은 원소별 행 생성으로 고정했습니다. 초기 실험의 `--arrays join/json`,
컬럼의 `mode`, `separator` 옵션은 제거했습니다. 이전 계획은 새로 생성해야 합니다.

## 코드 읽는 순서

전체 파일의 역할은 [파일별 역할 표](docs/file-map.md)에서 확인할 수 있습니다.
원본 C++ 실행용 입력과 설정은 [tshdf 예제](examples/tshdf/README.md)에 있습니다.

1. [학습·설계 가이드](docs/design-review.md): 대안, 결정 근거, 손으로 추적할 질문
2. [예시 계획](examples/columns.json): 입력에서 어떤 결과를 만들지 선언
3. [models.py](src/jsonparser/models.py): 계획의 입력 계약
4. [validation.py](src/jsonparser/validation.py): 선택한 배열 경로 수와 행 문맥 검사
5. [paths.py](src/jsonparser/paths.py): 경로 해석
6. [engine.py](src/jsonparser/engine.py): 레코드를 선택 컬럼으로 변환
7. [writer.py](src/jsonparser/writer.py): SAM의 바이트 규칙과 파일 공개
8. [reader.py](src/jsonparser/reader.py): 이벤트 스트림에서 레코드 경계 찾기
9. [analyzer.py](src/jsonparser/analyzer.py), [planner.py](src/jsonparser/planner.py): 관찰과 사용자 선택 연결

## 검증

```bash
python -m pytest -q
python -m ruff check .
```

GitHub Actions 설정은 Ubuntu와 Windows의 Python 3.11~3.13에서 같은 검사를 실행하도록 구성했습니다.
워크플로 파일의 존재는 CI 통과를 뜻하지 않습니다. 로컬 검증 환경과 결과는 작업 보고에 구분합니다.

현재 버전은 학습을 위한 첫 구현입니다. 다음 변경은 설계 검토를 거쳐 작은 단위로 진행합니다.
