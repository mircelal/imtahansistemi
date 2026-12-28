from datetime import datetime

from pydantic import BaseModel, Field


class AiBrainMaterialOut(BaseModel):
    id: int
    exam_kind: str
    monitor_variant: str | None = None
    title: str
    grade_level: int | None = None
    subject_name: str | None = None
    material_date: str | None = None
    notes: str | None = None
    original_filename: str
    content_type: str | None = None
    byte_size: int
    status: str
    status_message: str | None = None
    chunk_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AiBrainMaterialUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    grade_level: int | None = None
    subject_name: str | None = Field(default=None, max_length=128)
    material_date: str | None = Field(default=None, max_length=32)
    notes: str | None = None


class AiBrainBookOut(BaseModel):
    id: int
    title: str
    sector: str
    subject: str
    grade_level: int | None = None
    source: str
    source_url: str | None = None
    original_filename: str | None = None
    byte_size: int
    page_count: int
    pages_done: int
    status: str
    status_message: str | None = None
    n_text: int
    n_tesseract: int
    n_claude: int
    n_empty: int
    n_failed: int
    cost_usd: float
    topics_status: str = "pending"
    topics_message: str | None = None
    analysis_status: str = "pending"
    analysis_message: str | None = None
    difficulty: float | None = None
    assets_status: str = "pending"
    assets_message: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AiBrainAssetOut(BaseModel):
    id: int
    kind: str
    page_no: int
    topic_id: int | None = None
    topic_title: str | None = None
    category: str | None = None
    title: str | None = None
    caption: str | None = None
    description: str | None = None
    text: str | None = None
    word_count: int = 0
    width: int | None = None
    height: int | None = None
    hidden: bool = False


class AiBrainAssetUpdate(BaseModel):
    hidden: bool | None = None
    description: str | None = Field(default=None, max_length=1000)
    title: str | None = Field(default=None, max_length=255)


class AiBrainSetRunIn(BaseModel):
    from_q: int = Field(ge=1, le=200)
    to_q: int = Field(ge=1, le=200)
    qtype: str = Field(pattern="^(mcq|choice_group|grid_in|essay|tf)$")
    parts: int | None = Field(default=None, ge=1, le=12)
    choices: int | None = Field(default=None, ge=2, le=5)
    lines: int | None = Field(default=None, ge=1, le=40)
    rows: int | None = Field(default=None, ge=1, le=8)


class AiBrainSetSubjectIn(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    title: str | None = Field(default=None, max_length=120)
    subject: str | None = None
    count: int | None = Field(default=None, ge=0, le=100)
    from_q: int | None = Field(default=None, ge=1, le=100)
    to_q: int | None = Field(default=None, ge=1, le=100)
    book_ids: list[int] = []
    topic_ids: list[int] = []
    test_ids: list[int] = Field(default_factory=list, max_length=200)
    images: int | None = Field(default=None, ge=0, le=100)
    mix: list[float] = Field(default_factory=lambda: [30, 50, 20], min_length=3, max_length=3)


class AiBrainTestUpdate(BaseModel):
    format: str | None = None
    grade_level: int | None = Field(default=None, ge=1, le=11)
    subjects: list[str] | None = Field(default=None, min_length=1, max_length=10)


class AiBrainTestSource(BaseModel):
    id: int
    title: str
    sector: str
    format: str | None = None
    grade_level: int | None = None
    subjects: list[str]
    counts: dict[str, int]


class AiBrainBankCard(BaseModel):
    """«Bankdan hazır suallar» / «Köhnə sualların variantı» kartı."""

    format: str | None = None
    grade: int | None = Field(default=None, ge=1, le=11)
    source: str = Field(default="all", pattern="^(all|book|exam|ai)$")
    sources: list[str] = []
    counts: dict[str, int] = {}


class AiBrainImageCard(BaseModel):
    source: str = Field(default="book", pattern="^(all|book|exam|ai)$")
    sources: list[str] = []
    counts: dict[str, int] = {}
    schemes: dict[str, int] | None = None


class AiBrainPassageItem(BaseModel):
    sentences: int = Field(default=8, ge=3, le=50)
    questions: int = Field(default=4, ge=1, le=20)


class AiBrainPassagePer(BaseModel):
    texts: int = Field(default=0, ge=0, le=20)
    sentences: int = Field(default=8, ge=3, le=50)
    questions: int = Field(default=4, ge=1, le=20)
    items: list[AiBrainPassageItem] = []


class AiBrainPassageCard(BaseModel):
    source: str = Field(default="book", pattern="^(all|book|exam|ai)$")
    sources: list[str] = []
    per: dict[str, AiBrainPassagePer] = {}


class AiBrainSetCards(BaseModel):
    bank: AiBrainBankCard = AiBrainBankCard()
    variant: AiBrainBankCard = AiBrainBankCard()
    images: AiBrainImageCard = AiBrainImageCard()
    passages: AiBrainPassageCard = AiBrainPassageCard()


class AiBrainSetCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    format: str
    sector: str
    grade_level: int = Field(ge=1, le=11)
    subjects: list[AiBrainSetSubjectIn]
    shares: dict[str, int] = {}
    cards: AiBrainSetCards | None = None
    order: str = Field(default="difficulty", pattern="^(difficulty|topic|mixed)$")
    runs: list[AiBrainSetRunIn] = []
    sample_id: int | None = None


class AiBrainSampleUpdate(BaseModel):
    title: str | None = None
    format: str | None = None
    sector: str | None = None
    grade_level: int | None = Field(default=None, ge=1, le=11)
    subjects: list[str] | None = None


class AiBrainSampleOut(BaseModel):
    id: int
    title: str
    format: str
    subjects: list[str] | None = None
    sector: str
    grade_level: int | None = None
    original_filename: str
    byte_size: int
    page_count: int
    status: str
    status_message: str | None = None
    n_questions: int
    cost_usd: float
    analysis: dict | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class AiBrainSampleQuestionOut(BaseModel):
    id: int
    number: int
    kind: str | None = None
    text: str
    pages: list[int] | None = None
    analysis: dict | None = None

    model_config = {"from_attributes": True}


class AiBrainSetOut(BaseModel):
    model_config = {"from_attributes": True}

    id: int
    title: str
    format: str
    sector: str
    grade_level: int
    config: dict | None = None
    status: str
    status_message: str | None = None
    n_items: int
    n_done: int
    n_flagged: int
    cost_usd: float
    created_at: datetime


class AiBrainSetItemOut(BaseModel):
    model_config = {"from_attributes": True}

    id: int
    set_id: int | None = None
    number: int
    section: str
    subject: str | None = None
    qtype: str
    multi: bool
    target: str
    topic_id: int | None = None
    topic_title: str | None = None
    origin: str
    group_no: int | None = None
    source_question_id: int | None = None
    asset_id: int | None = None
    want_image: bool
    passage: str | None = None
    stem: str | None = None
    image_url: str | None = None
    options: dict | None = None
    answer_1: str | None = None
    answer_2: str | None = None
    explanation: str | None = None
    bloom: int | None = None
    steps: int | None = None
    difficulty: float | None = None
    source_page: int | None = None
    status: str
    flag_reason: str | None = None
    book_title: str | None = None
    book_id: int | None = None
    topic_start_page: int | None = None
    topic_end_page: int | None = None


class AiBrainSetDetail(BaseModel):
    set: AiBrainSetOut
    items: list[AiBrainSetItemOut]


class AiBrainSetCommit(BaseModel):
    course_id: int | None = None
    subject_id: int | None = None
    exam_id: int | None = None
    only_approved: bool = True


class AiBrainSetItemUpdate(BaseModel):
    stem: str | None = Field(default=None, max_length=10000)
    choices: list[dict] | None = None
    correct_key: str | None = Field(default=None, max_length=20)
    explanation: str | None = Field(default=None, max_length=10000)
    passage: str | None = Field(default=None, max_length=20000)
    status: str | None = Field(default=None, pattern="^(draft|approved|rejected)$")


class AiBrainBookTopicOut(BaseModel):
    id: int
    order_no: int
    section: str | None = None
    title: str
    printed_page: int | None = None
    start_page: int | None = None
    end_page: int | None = None
    source: str
    difficulty: float | None = None
    metrics: dict | None = None


class AiBrainDifficultyRow(BaseModel):
    sector: str
    subject: str
    grade_level: int | None = None
    books: int
    topics: int
    difficulty: float
    bloom: list[int]
    bloom_avg: float | None = None
    sentence_len: float | None = None
    concept_density: float | None = None
    steps_avg: float | None = None


class AiBrainBookTopicIn(BaseModel):
    section: str | None = Field(default=None, max_length=255)
    title: str = Field(min_length=1, max_length=512)
    start_page: int | None = Field(default=None, ge=1)
    end_page: int | None = Field(default=None, ge=1)


class AiBrainBookTopicsUpdate(BaseModel):
    items: list[AiBrainBookTopicIn] = Field(max_length=500)


class AiBrainBookUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    sector: str | None = None
    subject: str | None = None
    grade_level: int | None = Field(default=None, ge=1, le=11)


class AiBrainBookPageOut(BaseModel):
    page_no: int
    method: str
    quality: float | None = None
    weak: bool
    cost_usd: float
    chars: int
    content: str | None = None


class AiBrainTestOut(BaseModel):
    id: int
    title: str
    sector: str
    subject: str
    subjects: list[str] | None = None
    format: str | None = None
    grade_level: int | None = None
    original_filename: str
    byte_size: int
    status: str
    status_message: str | None = None
    assets_status: str | None = None
    assets_message: str | None = None
    n_questions: int
    n_flagged: int
    cost_usd: float
    created_at: datetime

    model_config = {"from_attributes": True}


class AiBrainTestQuestionOut(BaseModel):
    id: int
    order_no: int
    subject: str | None = None
    qtype: str
    stem: str
    options: dict | None = None
    answer_1: str | None = None
    answer_2: str | None = None
    explanation: str | None = None
    topic_id: int | None = None
    topic_title: str | None = None
    bloom: int | None = None
    steps: int | None = None
    difficulty: float | None = None
    has_image: bool
    status: str
    flag_reason: str | None = None
    bank_question_id: int | None = None

    model_config = {"from_attributes": True}


class AiBrainTestQuestionUpdate(BaseModel):
    correct_key: str | None = Field(default=None, max_length=12)
    topic_id: int | None = None
    status: str | None = Field(default=None, pattern="^(draft|approved|rejected)$")
    explanation: str | None = None
    stem: str | None = Field(default=None, min_length=1)


class AiBrainTestCommit(BaseModel):
    question_ids: list[int] = Field(min_length=1, max_length=500)


class AiBrainTopicOption(BaseModel):
    id: int
    label: str


class AiBrainSourceCreate(BaseModel):
    url: str = Field(min_length=8, max_length=1024)
    name: str | None = Field(default=None, max_length=255)


class AiBrainSourceOut(BaseModel):
    id: int
    name: str
    url: str
    kind: str
    item_count: int
    status_message: str | None = None
    scanned_at: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class AiBrainSourceItemOut(BaseModel):
    id: int
    url: str
    title: str
    sector: str | None = None
    subject: str | None = None
    grade_level: int | None = None
    part: int | None = None
    file_name: str | None = None
    book_id: int | None = None
    book_status: str | None = None
    test_id: int | None = None
    sample_id: int | None = None


class AiBrainImportItem(BaseModel):
    id: int
    sector: str
    subject: str
    grade_level: int = Field(ge=1, le=11)
    title: str | None = Field(default=None, max_length=255)


class AiBrainImportRequest(BaseModel):
    items: list[AiBrainImportItem] = Field(min_length=1, max_length=500)
    target: str = Field(default="book", pattern="^(book|test|sample)$")
    format: str | None = Field(default=None, max_length=32)


class AiBrainImportResult(BaseModel):
    created: int
    skipped: int


class AiBrainTopicOut(BaseModel):
    id: int
    exam_kind: str
    grade_level: int | None = None
    subject_name: str
    topic_title: str
    subtopic_title: str | None = None
    sort_order: int = 0
    source: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AiBrainTopicCreate(BaseModel):
    exam_kind: str
    grade_level: int | None = None
    subject_name: str = Field(min_length=1, max_length=128)
    topic_title: str = Field(min_length=1, max_length=512)
    subtopic_title: str | None = Field(default=None, max_length=512)
    sort_order: int = 0


class AiBrainTopicUpdate(BaseModel):
    grade_level: int | None = None
    subject_name: str | None = Field(default=None, max_length=128)
    topic_title: str | None = Field(default=None, max_length=512)
    subtopic_title: str | None = Field(default=None, max_length=512)
    sort_order: int | None = None


class AiBrainTopicImportResult(BaseModel):
    imported: int
    skipped: int = 0
    message: str = ""


class BrainGenerateSubjectSpec(BaseModel):
    subject_name: str = Field(min_length=1, max_length=128)
    topic_titles: list[str] = Field(default_factory=list)
    count: int = Field(default=5, ge=1, le=40)
    difficulty: str = "medium"
    grade_level: int | None = None
    # None → request.qtype
    qtype: str | None = None


class BrainGenerateRequest(BaseModel):
    exam_kind: str
    grades: list[int] = Field(default_factory=list)
    subjects: list[BrainGenerateSubjectSpec] = Field(min_length=1)
    qtype: str = "mcq"
    options_per_question: int = Field(default=5, ge=2, le=5)


class BrainGeneratedItem(BaseModel):
    qtype: str
    difficulty: str
    stem: str
    options: dict | None = None
    points: float = 1.0
    explanation_text: str | None = None
    subject_name: str | None = None
    topic_title: str | None = None
    grade_level: int | None = None
    metadata: dict | None = None


class BrainGenerateResult(BaseModel):
    questions: list[BrainGeneratedItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    context_chunks_used: int = 0


class BrainBookletRequest(BaseModel):
    """AI draft suallarından Word kitabça (imtahan yazmadan)."""

    exam_kind: str
    title: str = Field(default="AI Beyni imtahanı", max_length=255)
    options_per_question: int = Field(default=5, ge=2, le=5)
    variant: str = Field(default="A", max_length=8)
    questions: list[BrainGeneratedItem] = Field(min_length=1, max_length=200)

