"""LLM 없이 도는 부분의 시험: 시험지 빈칸 분리, 근거 대조, 답 비교, A/B 통계."""
from study import evaluate
from study.ingest import BLANK, norm

LECTURE = {"pages": [{"n": 1, "text": "신경망 입력값은 정규화를 통해 크기를 맞춘다."},
                     {"n": 2, "text": "Flatten 레이어는 2차원 이미지를 1차원 벡터로 펼친다. 28 × 28 → 784"}]}


def blanks(text):
    return [a or b for a, b in BLANK.findall(text)]


def test_blank_keeps_code_identifiers():
    # 밑줄이 들어간 코드(load_data, x_train)를 빈칸으로 잘못 자르지 않는다
    text = 'keras.datasets.____mnist.load_data()____\nx_train = x_train.astype("___float32___")'
    assert blanks(text) == ["mnist.load_data()", "float32"]


def test_blank_variants():
    assert blanks("conda ___create___ ___--name___ dl") == ["create", "--name"]
    assert blanks("batch_size=___128___, validation_split=___0.1___") == ["128", "0.1"]
    assert blanks("CNN  _Convolutional Neural Network___________") == ["Convolutional Neural Network"]
    assert blanks("loss=sparse_categorical_crossentropy, pool_size = 2") == []


def test_norm_ignores_spacing_and_marks():
    assert norm("Flatten()") == norm("flatten") and norm("26 × 26 × 32") == norm("26 x 26 x 32")


def test_ground_accepts_real_quote():
    q = {"page": 1, "evidence": "입력값은 정규화를 통해", "stem": "입력값은 ____ 를 통해", "answer": "정규화", "type": "개념 빈칸"}
    assert evaluate.ground(q, LECTURE, need_answer=True) is None


def test_ground_rejects_invented_quote_wrong_page_and_missing_answer():
    base = {"stem": "____ 이다", "type": "개념 빈칸"}
    assert "근거 구절" in evaluate.ground(base | {"page": 1, "evidence": "입력값은 표준화를 통해 맞춘다", "answer": "정규화"}, LECTURE, True)
    assert "쪽 번호" in evaluate.ground(base | {"page": 9, "evidence": "입력값은 정규화를 통해", "answer": "정규화"}, LECTURE, True)
    assert "정답" in evaluate.ground(base | {"page": 1, "evidence": "입력값은 정규화를 통해", "answer": "드롭아웃"}, LECTURE, True)


def test_ground_alias_and_calc():
    q = {"page": 2, "evidence": "2차원 이미지를 1차원 벡터로 펼친다", "stem": "____ 레이어", "answer": "플랫튼",
         "aliases": ["Flatten"], "type": "개념 빈칸"}
    assert evaluate.ground(q, LECTURE, True) is None
    calc = {"page": 2, "evidence": "28 × 28 → 784", "stem": "14 × 14 는 ____", "answer": "196", "type": "계산"}
    assert evaluate.ground(calc, LECTURE, True) is None  # 계산 문제의 정답은 원문에 없어도 된다


def test_answers_overlap_blocks_judge_mistakes():
    q = lambda a, *al: {"answer": a, "aliases": list(al)}
    assert evaluate.answers_overlap({"answer": "env"}, q("conda env list"))
    assert evaluate.answers_overlap({"answer": "Flatten()"}, q("Flatten"))
    assert not evaluate.answers_overlap({"answer": "adam"}, q("rmsprop"))
    assert not evaluate.answers_overlap({"answer": "softmax"}, q("Yoshua Bengio"))
    assert not evaluate.answers_overlap({"answer": "1"}, q("128"))  # 숫자는 완전히 같아야 한다
    assert evaluate.answers_overlap({"answer": "0.1"}, q("0.1"))


def rows(hits):
    return [{"hit": 0 if h else None} for h in hits]


def test_compare_same_rate_is_inconclusive():
    c = evaluate.compare(rows([1] * 8 + [0] * 13), rows([0] * 13 + [1] * 8))
    assert c["diff"] == 0 and c["low"] < 0 < c["high"] and c["verdict"] == "판단 보류"
    assert 0.35 < c["mde"] < 0.5 and c["only_a"] == 8 and c["only_b"] == 8


def test_compare_clear_win():
    c = evaluate.compare(rows([0] * 40), rows([1] * 30 + [0] * 10))
    assert c["low"] > 0 and c["verdict"] == "B가 높음"


def test_compare_needs_pairs():
    assert evaluate.compare([], []) is None and evaluate.compare(rows([1, 0]), rows([1])) is None


def test_level_of():
    from study.generate import level_of
    assert level_of({"level": "advanced", "type": "개념 빈칸"}) == "advanced"  # 매겨 둔 난이도가 우선
    assert level_of({"level": "basic", "type": "계산"}) == "basic"
    assert level_of({"type": "계산"}) == "advanced"  # 난이도가 없는 예전 문제는 유형으로 어림
    assert level_of({"type": "개념 빈칸", "level": "어려움"}) == "basic"


def test_tidy_concepts_and_style():
    from study.generate import MAX_KEY, clean_style, tidy_concepts
    a = {"concepts": [{"name": "정규화", "explanation": "설명", "importance": "매우 중요", "details": ["가", "나"]},
                      {"explanation": "이름 없음"}, "잘못된 값",
                      {"name": "글꼴", "explanation": "설명", "importance": "참고", "details": ["길게"], "example": "예"},
                      {"name": "빈 설명", "explanation": " "},
                      *[{"name": f"핵심{i}", "explanation": "설명", "importance": "핵심", "details": list("가나다라마")} for i in range(7)]]}
    cs = tidy_concepts(a)
    by = {c["name"]: c for c in cs}
    assert "빈 설명" not in by
    assert by["정규화"]["importance"] == "보통" and by["정규화"]["details"] == ["가"] and by["정규화"]["example"] == ""
    assert by["글꼴"]["details"] == [] and by["글꼴"]["example"] == ""          # 참고는 한 줄만
    assert sum(c["importance"] == "핵심" for c in cs) == MAX_KEY and len(by["핵심0"]["details"]) == 4
    assert [c["importance"] for c in cs] == sorted((c["importance"] for c in cs), key=["핵심", "보통", "참고"].index)
    kept = tidy_concepts({"concepts": [{"name": "글꼴", "explanation": "설명", "importance": "참고", "details": ["길게"], "example": "예"}]}, "전부 자세히")
    assert kept[0]["details"] == ["길게"] and kept[0]["example"] == "예"          # 프롬프트를 주면 자르지 않는다
    assert clean_style("  용어\n위주로   짧게 ") == "용어 위주로 짧게"
    assert len(clean_style("가" * 2000)) == 500 and clean_style(None) == ""
