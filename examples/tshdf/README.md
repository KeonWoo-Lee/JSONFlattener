# tshdf 실제 실행용 예제

주문 한 개에 상품 여섯 개가 들어 있는 orders.json을 tshdf로 읽고,
주문 정보가 반복되는 여섯 행의 VARIABLE SAM을 생성하는 예제입니다.

**현재 검증 상태: 원본 tshdf의 실제 변환은 아직 실행하지 못했습니다.**
현재 PC의 실행 파일은 Linux x86-64 ELF이고, Windows에서 직접 실행하면 WinError 193입니다.
WSL은 설치되지 않았으며 Docker 명령도 없습니다.
expected.sam은 소스 동작을 따라 작성한 예상값이고, 실제 실행 결과가 아닙니다.

## 파일과 동작

|파일|역할|
|---|---|
|orders.json|주문 하나, 상품 6개, 출력에서 제외할 필드가 있는 입력|
|orders.ini|상품 배열을 행의 기준으로 삼고 네 업무 컬럼을 선택하는 설정|
|tshdf.conf|예제 파서를 nlohmann으로 명시|
|expected.sam|Flattener::emit과 SamWriter를 읽고 작성한 예상 결과|
|run.sh|실제 바이너리로 구조 분석·INI 생성·시험 실행·변환·예상값 비교|

## Linux에서 실행

예제 디렉터리를 Linux로 가져온 뒤 실제 tshdf 실행 파일의 절대 경로를 넘깁니다.

```bash
bash run.sh /absolute/path/to/TeraStream/back/tshdf/tshdf
```

매번 새 results/run.XXXXXX 디렉터리를 만듭니다. 그 안에서 다음 명령을 순서대로 실행합니다.
원본 예제와 이전 실행 결과는 덮어쓰지 않습니다.

```bash
/absolute/path/to/tshdf --help
/absolute/path/to/tshdf --infer-schema json orders.json
/absolute/path/to/tshdf --make-ini json orders.json generated.ini
/absolute/path/to/tshdf --test-run orders.ini 10
/absolute/path/to/tshdf orders.ini
```

generated.ini는 tshdf가 모든 경로에서 자동으로 만든 기본 설정을 학습하기 위한 파일입니다.
실제 변환은 필요한 컬럼과 상품 포트만 지정한 orders.ini로 실행합니다.
--test-run은 SAM 파일을 기록하지 않습니다. 마지막 명령이 변환을 수행합니다.
각 명령의 표준 출력·오류는 실행 디렉터리의 별도 .log 파일에 저장됩니다.
실행에 실패하면 해당 로그를 확인하고, 바이너리의 Linux 공유 라이브러리 의존성도 확인해야 합니다.

## 예상되는 출력 의미

```text
__parent_id,__seq,order_id,customer_name,sku,quantity
1,1,101,김개발,SKU-1,1
1,2,101,김개발,SKU-2,2
1,3,101,김개발,SKU-3,3
1,4,101,김개발,SKU-4,4
1,5,101,김개발,SKU-5,5
1,6,101,김개발,SKU-6,6
```

첫 줄은 설명용입니다. 실제 SAM에는 헤더가 없습니다.
city와 internal_note는 선택하지 않았으므로 출력하지 않습니다.
port_write_id=N은 포트 자신의 __id를 제외하지만,
자식 포트의 __parent_id와 __seq는 항상 붙는 것으로 소스에서 확인했습니다.
따라서 새 Python 엔진의 네 업무 컬럼 결과와는 앞의 두 컬럼이 다릅니다.

학습할 때 orders.ini의 /id는 부모 레코드에서 읽고,
/items/sku는 현재 상품에서 읽는다는 점을 Flattener::setup의 owner 결정과 연결해 보세요.
상품 원소 여섯 개를 순회할 때 부모의 현재 node는 유지되고 상품 node만 바뀌므로 주문 정보가 반복됩니다.

run.sh는 실제 결과가 expected.sam과 바이트 단위로 일치할 때만 검증 성공을 출력합니다.
원본 tshdf의 복수 배열 정책과 새 Python 엔진의 복수 배열 차단 규칙은 별도로 비교해야 합니다.
