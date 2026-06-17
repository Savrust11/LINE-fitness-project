# Phase 2 Requirements: Aptitude Screening & Contract Flow (TECHLINICS)

> **Revision History**
> - v1: Handwritten application letter + OCR + AI evaluation (DEPRECATED — see git history)
> - **v2 (current): 15-question A/B aptitude test + 30-min delayed result + contract**

## 1. Overview

Phase 2 implements the **applicant screening pipeline** corresponding to steps 03〜06 of the TECHLINICS user flow:

```
03. 公式LINE（審査用）→ 04. 適性診断(Web) → 30分後発表 → 05. 契約 → 06. 決済(Stripe)
```

Instead of a handwritten letter, applicants take a **15-question A/B aptitude test on a Web page** (linked from LINE① official account). To enhance the official atmosphere, the result is **deliberately delivered 30 minutes after submission** — not instantly. Passers receive a contract URL via LINE Push; failures receive a rejection message.

### Scope

| # | Feature | Description |
|---|---------|-------------|
| 2-1 | LINE Webhook Server (LINE①) | Receive events, send aptitude test URL to applicants |
| 2-2 | Aptitude Test Web App | 15-question A/B test page, scoring, submission |
| 2-3 | Test Scoring Engine | Deterministic scoring: total + hard-gate evaluation |
| 2-4 | 30-Minute Delayed Result Delivery | Scheduled LINE Push notification |
| 2-5 | Electronic Contract Integration | CloudSign-based contract creation for passers |
| 2-6 | Identity Tracking | Link LINE user_id ↔ test session ↔ contract ↔ payment |

### Out of Scope (moved to later phases)

- OCR / handwritten text extraction → **REMOVED**
- AI-based content scoring (Claude API) → **REMOVED from Phase 2**
- Member LINE② onboarding hearing → Phase 4
- My Page dashboard → Phase 6
- Payment integration (Stripe) → Phase 3

---

## 2. System Architecture

```
Applicant
   │  scans QR / clicks LP link → adds LINE①
   ▼
LINE Official Account ①  (審査用)
   │  follow event → bot replies welcome + test URL
   ▼
┌─────────────────────────────────────────────────────────────────────┐
│  webhook_server.py  (Flask, port 8000)                              │
│  POST /webhook                                                       │
│  - Verify X-Line-Signature (HMAC-SHA256)                            │
│  - On follow → send welcome message + test URL with token           │
│  - On text msg → reply guidance                                      │
└────────────────────────────┬────────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────────┐
│  Web App (Flask, /test/<session_token>)                             │
│  - Render 15-question A/B test form                                  │
│  - On submit → store answers + timestamp                            │
│  - Show "結果は30分後に LINE でお知らせします" page                  │
└────────────────────────────┬────────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────────┐
│  scoring_engine.py                                                   │
│  - Calculate score (correct / 15)                                   │
│  - Apply hard-gate rules (Q9, Q15)                                  │
│  - Determine pass / fail + fail_reason                              │
│  - Persist to applicants.json                                       │
└────────────────────────────┬────────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────────┐
│  result_scheduler.py  (APScheduler)                                  │
│  - Schedule LINE Push at submitted_at + 30 minutes                  │
│  - Job: send_result(user_id, result)                                │
└────────────────────────────┬────────────────────────────────────────┘
                             │
                    ┌────────┴────────┐
          PASS ◄────┤                 ├────► FAIL
            │       └─────────────────┘       │
            ▼                                 ▼
┌─────────────────────┐             ┌──────────────────────┐
│  contract_service   │             │  line_push           │
│  - Create contract  │             │  - Send rejection    │
│  - Get sign URL     │             │  - Show re-take      │
│  - LINE Push URL    │             │    policy            │
└─────────┬───────────┘             └──────────────────────┘
          │ (after applicant signs)
          ▼
┌─────────────────────────────────────────────────────────────────────┐
│  contract_webhook.py  POST /contract/webhook                         │
│  - Receive CloudSign completion event                                │
│  - Update status → "contract_signed"                                │
│  - Send payment URL (Phase 3 hook)                                  │
└─────────────────────────────────────────────────────────────────────┘
```

---

## 3. Component Requirements

### 3-1. LINE Webhook Server (`webhook_server.py`)

**Framework:** Flask  
**Endpoint:** `POST /webhook`  
**Port:** 8000

#### 3-1-1. Signature Verification
- Every request MUST be verified using `X-Line-Signature` (HMAC-SHA256, key = `LINE_CHANNEL_SECRET_SCREENING`).
- Reject with `403` if signature invalid or absent.
- Respond `200 OK` within 1 second (LINE platform requirement).

#### 3-1-2. Event Routing

| Event | Action |
|-------|--------|
| `follow` | Generate unique `session_token` → save `{session_token, user_id, status: "registered"}` → send welcome + test URL |
| `message` / `text` | If user already passed/pending → reply status. Else → resend test URL |
| `unfollow` | Mark applicant as `withdrawn` |
| Other | `200 OK`, no action |

#### 3-1-3. Test URL Generation
- Format: `https://{HOST}/test/{session_token}`
- `session_token`: URL-safe random 32-byte string (`secrets.token_urlsafe(32)`)
- Maps 1:1 to a LINE `user_id` (stored in `sessions.json`)
- Single-use: once submitted, token cannot reopen the form

#### 3-1-4. Duplicate Guard
- Record processed `event_id` in state. Skip already-processed events (LINE retries).

#### 3-1-5. Health Check
- `GET /health` → `200 OK` with `{"status": "ok", "phase": 2}`

---

### 3-2. Aptitude Test Web App

**Routes:**

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/test/<session_token>` | Render test form |
| `POST` | `/test/<session_token>/submit` | Receive answers, score, schedule result |
| `GET` | `/test/<session_token>/done` | "結果は30分後に LINE でお知らせします" page |

#### 3-2-1. Form Rendering (`GET /test/<session_token>`)

**Validation before render:**
- `session_token` exists in `sessions.json` → otherwise `404`
- Session `status` must be `"registered"` → otherwise show "回答済み" or "期限切れ" page
- Session `created_at` within 7 days → otherwise expired

**Rendered Content:**
- TECHLINICS branding header (matches LP design)
- 15 questions in order (see §4)
- Each question: radio buttons for A / B (both must be selected before submit)
- Single submit button at bottom: 「回答を確定する」
- JavaScript validation: all 15 must be answered before submission

**Frontend:** Server-rendered Jinja2 template (no SPA needed). Tailwind CSS for styling.

#### 3-2-2. Submission (`POST /test/<session_token>/submit`)

**Body:** `application/x-www-form-urlencoded`
- `q1=A`, `q2=B`, ..., `q15=B` (all 15 required)

**Processing (synchronous, < 1s):**
1. Validate session token (re-check status).
2. Validate all 15 answers present and value ∈ {"A", "B"}.
3. Call `scoring_engine.score(answers)` → returns result object.
4. Update session: `status = "submitted"`, `answers = {...}`, `submitted_at = now`, `result = {...}`.
5. Schedule result delivery via `result_scheduler.schedule(user_id, run_at = submitted_at + 30min)`.
6. Redirect to `/test/<session_token>/done`.

#### 3-2-3. Completion Page (`GET /test/<session_token>/done`)

```
━━━━━━━━━━━━━━━
回答ありがとうございました。
━━━━━━━━━━━━━━━

審査結果は、30分後に
公式LINEへお送りします。

しばらくお待ちください。
```

No score or hint of pass/fail leaked.

---

### 3-3. Test Scoring Engine (`scoring_engine.py`)

#### 3-3-1. Answer Key (correct option per question)

| Q# | Correct | Hard Gate? |
|----|:-------:|:----------:|
| Q1 | A | — |
| Q2 | B | — |
| Q3 | A | — |
| Q4 | B | — |
| Q5 | A | — |
| Q6 | B | — |
| Q7 | A | — |
| Q8 | B | — |
| **Q9** | **A** | **YES** — selecting B triggers immediate FAIL |
| Q10 | B | — |
| Q11 | A | — |
| Q12 | B | — |
| Q13 | A | — |
| Q14 | B | — |
| **Q15** | **B** | **YES** — selecting A triggers immediate FAIL |

> **Hard gates:** Q9 and Q15 are explicitly marked 「不合格」 in the client spec, suggesting they are **hard disqualifiers** regardless of total score. Confirm with client.

#### 3-3-2. Scoring Logic

```python
def score(answers: dict[str, str]) -> dict:
    correct_count = sum(
        1 for q, ans in answers.items() if ans == ANSWER_KEY[q]
    )
    
    # Hard-gate check (Q9, Q15)
    hard_gate_failed = (
        answers["q9"] == "B" or answers["q15"] == "A"
    )
    
    if hard_gate_failed:
        return {
            "correct": correct_count,
            "total": 15,
            "passed": False,
            "fail_reason": "hard_gate",  # Q9 or Q15
            "failed_questions": [
                q for q in ("q9", "q15")
                if answers[q] != ANSWER_KEY[q]
            ],
        }
    
    if correct_count >= 11:  # 70% threshold
        return {
            "correct": correct_count,
            "total": 15,
            "passed": True,
            "fail_reason": None,
        }
    
    return {
        "correct": correct_count,
        "total": 15,
        "passed": False,
        "fail_reason": "below_threshold",
    }
```

#### 3-3-3. Pass Criteria

1. **No hard-gate failure** (Q9 ≠ B AND Q15 ≠ A), AND
2. **Total correct ≥ 11 / 15** (≥ 73.3%)

Both must hold. Either failure → FAIL.

---

### 3-4. 30-Minute Delayed Result Delivery (`result_scheduler.py`)

#### 3-4-1. Why Delay?
Client spec: 「審査の厳格さとオフィシャル感を担保するため、即時判定ではなく『あえて30分後に合否を発表』する仕様」  
→ Builds anticipation, signals that a thorough review occurred (even though it's deterministic).

#### 3-4-2. Implementation

**Library:** APScheduler (already in `requirements.txt` from Phase 1)

**Job Storage:** `SQLAlchemyJobStore` with SQLite (`storage/jobs.db`)
- Persistent: survives server restarts (critical — a crash must not lose pending result jobs)

**Scheduling:**
```python
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore

scheduler = BackgroundScheduler(
    jobstores={"default": SQLAlchemyJobStore(url="sqlite:///storage/jobs.db")}
)
scheduler.start()

def schedule_result(user_id: str, session_token: str, run_at: datetime):
    scheduler.add_job(
        func=send_result,
        trigger="date",
        run_date=run_at,
        args=[user_id, session_token],
        id=f"result_{session_token}",
        replace_existing=False,
    )
```

#### 3-4-3. Result Delivery Job

```python
def send_result(user_id: str, session_token: str):
    session = sessions.get(session_token)
    if session["result"]["passed"]:
        contract_url = contract_service.create_contract(
            user_id=user_id,
            display_name=session["display_name"],
        )
        line_push.send_pass_message(user_id, contract_url)
        sessions.update(session_token, {
            "status": "passed",
            "contract_url": contract_url,
            "result_delivered_at": datetime.now().isoformat(),
        })
    else:
        line_push.send_fail_message(user_id, session["result"]["fail_reason"])
        sessions.update(session_token, {
            "status": "failed",
            "result_delivered_at": datetime.now().isoformat(),
        })
```

#### 3-4-4. Edge Cases

| Scenario | Behavior |
|----------|----------|
| Server crash before job fires | APScheduler reloads job from SQLite jobstore on restart; if `run_at` already passed, fire immediately |
| User submits, then unfollows LINE within 30 min | Push API will fail; log error, mark session as `result_delivery_failed`, alert admin |
| Duplicate submission (impossible due to single-use token, but defensive) | Reject with 400; existing job remains |

#### 3-4-5. Configuration

- `RESULT_DELAY_MINUTES=30` (env var; allow tuning for testing — e.g., `RESULT_DELAY_MINUTES=1` in dev)

---

### 3-5. Electronic Contract Service Integration (`contract_service.py`, `contract_webhook.py`)

#### 3-5-1. Service
**CloudSign (クラウドサイン)** — confirmed via client typo correction (was「クラウドワークス」which is a different service).

API base URL: `https://api.cloudsign.jp/v1`  
Auth: `Bearer {CLOUDSIGN_API_KEY}`

#### 3-5-2. Contract Creation Flow
On PASS result delivery:
1. `POST /documents` — create from `CONTRACT_TEMPLATE_ID`, inject applicant name + LINE user_id (as external_id)
2. `POST /documents/{id}/participants` — add applicant as signer (link-only mode if email unknown)
3. `GET /documents/{id}/sign_url` — retrieve unique signing URL
4. Store `contract_document_id` and `contract_url` in session
5. Send contract URL via LINE Push (see §10-3)

#### 3-5-3. Contract Webhook (`POST /contract/webhook`)
On signed event:
1. Verify CloudSign signature
2. Look up session by `external_id` (LINE user_id)
3. Update `status: "contract_signed"`, `signed_at: now`
4. **Phase 3 hook:** send Stripe payment URL via LINE Push
5. On declined → notify admin via LINE Push to `ADMIN_LINE_USER_ID`

#### 3-5-4. Expiry
- Signed within 7 days → reminder via LINE Push (`CONTRACT_EXPIRY_REMINDER_DAYS=7`)
- Signed within 14 days → mark `contract_expired`, notify admin

---

### 3-6. Identity Tracking (`session_store.py`)

#### 3-6-1. Problem
LINE① (screening) and LINE② (member) are separate accounts — `user_id` differs across them. Need a unified identifier that survives the LINE① → contract → payment → LINE② handoff.

#### 3-6-2. Strategy (proposed — confirm with client)

| Stage | Identifier captured |
|-------|---------------------|
| LINE① follow | `line1_user_id`, `display_name`, `session_token` |
| Contract signing | + email (from CloudSign signing process) |
| Payment | + Stripe `customer_id` (linked via email) |
| LINE② follow | match by email → link `line2_user_id` |

**Email as the cross-stage anchor.** Required during CloudSign signing — that's the natural collection point.

#### 3-6-3. Session Record (see §6 Data Models)

---

## 4. The 15 Aptitude Questions (verbatim, fixed text)

> Source: client spec dated 2026-05-23. **Do not modify wording.** Display in this exact order.

### 第1章：極限状態での「社会性（責任・プライド）」を炙り出す罠（7問）

**Q1.** プロジェクトの進行中、チームメンバーの1人が重大なミスを犯し、あなたにも実害（評価の低下や損失）が及びました。あなたの最初の感情に最も近いものは？
- **A（合格）** 「自分の管理や根回しで、このリスクを事前に回避できなかったか」という自責の念。
- **B** 「なぜ自分が巻き込まれなければならないのか」という不条理さへの強いストレス。

**Q2.** あなたがこれまで「仕事や人間関係」において、最も強い嫌悪感を抱いた人間の行動はどれですか？
- **A** 自分のキャパシティを超えているのに、無理をして周囲に余計な気を遣わせる行為。
- **B（合格）** 途中で限界を感じたからといって、最初に合意した約束や規律を一方的に投げ出す行為。

**Q3.** 親しいグループでの旅行中、あなたが事前に「絶対に遅れてはならない」と約束していた集合時間に、どうしても外せない突発的なトラブルで15分遅刻することが確定しました。連絡を入れる際のあなたの心理は？
- **A（合格）** 理由が何であれ、「約束を破り、他人の時間を奪う無能な存在」に自分が成り下がったことへの強烈な屈辱感。
- **B** 正当な理由（トラブル）があるのだから、仲間もきっと状況を理解し、許してくれるだろうという心理。

**Q4.** 長年守ってきた、あなた自身の「誰にも明かしていない秘密やコンプレックス」があります。これを他人に開示せざるを得ない状況になった時、あなたが最も恐れることは何ですか？
- **A** 自分のプライバシーや内面的な聖域が侵され、土足で踏み荒らされること。
- **B（合格）** その秘密によって、周囲の自分に対するこれまでの信頼や「有能だという評価」が揺らぐこと。

**Q5.** あなたが所属する組織やコミュニティの「ルール」が、明らかに今の時代に合っておらず、非合理的だと感じた場合、どう行動しますか？
- **A（合格）** ルールが改定されるまでは、どんなに不条理で非効率であっても、その規律を完全に遵守する。
- **B** 周囲と調整を図りつつ、自分に都合の良いようにルールを解釈・変更して効率を優先する。

**Q6.** あなたが「裏切られた」と最も強く感じる瞬間はどちらですか？
- **A** 自分が信頼して投資したシステムや環境が、期待通りの成果を提供してくれなかった時。
- **B（合格）** 自分が全力を尽くしている中で、ビジネスパートナーや仲間が「モチベーションの低下」を理由に失速した時。

**Q7.** あなたにとって「食事」とは、人生におけるどのような位置づけですか？
- **A（合格）** 自身の肉体と脳という「ハードウェア」を、常に最高最適に駆動させるための精密な燃料補給。
- **B** 心を満たし、人間関係を円滑にし、日常の幸福度を直接的に高めるための最高のエンターテインメント。

### 第2章：内面的な美学・規律観（残り8問）

**Q8.** あなたが他人の「容姿や体型（太っている、引き締まっている等）」を見た時、無意識に脳内で処理している情報はどちらですか？
- **A** 「優しそう」「華やか」など、その人が周囲に与える印象やキャラクター。
- **B（合格）** 「自己管理ができているか」「規律ある生活を送っているか」という、内面のバグの有無。

**Q9. [HARD GATE]** あなたにとって「長年追い求めていた大きな目標」を達成した特別な夜。親しい仲間から盛大な祝宴に誘われたが、翌朝にはシステムで規定された強度の高いルーティンが控えている。
- **A（合格）** 祝宴には参加するが、事前にシステムで許容された範囲の食事と水にとどめ、自らの規律を最優先する。
- **B（不合格）** 周囲がお祝いしてくれている空気を読み、明日のルーティンに支障が出ない範囲で「多少の」お酒や食事を口にする。

**Q10.** あなたが過去の人生において、最も「強い万能感（自分が世界の中心にいるような感覚）」を得たのは、どのような瞬間ですか？
- **A** 大きな成果を上げ、周囲から称賛され、自分の能力が世間に全面的に認められた時。
- **B（合格）** 誰も見ていない孤独な環境で、自分の決めた過酷なタスクや規律を、寸分の狂いなくやり遂げた時。

**Q11.** 10年後のあなた自身の理想像を想像した時、最も「失いたくない（絶対に維持していたい）」ものは何ですか？
- **A（合格）** エネルギーに満ち溢れ、一切の衰えを感じさせない強靭な肉体と、冴え渡る脳。
- **B** 経済的な余裕や、積み上げてきた社会的ポジション、目に見える資産。

**Q12.** あなたが「老化（老い）」に対して抱く恐怖の本質は、次のうちどちらですか？
- **A** 見た目が衰えることで、周囲からの魅力や異性としての関心が薄れていくこと。
- **B（合格）** 身体機能や認知機能が低下し、自分の意思通りに肉体や人生をコントロールできなくなること。

**Q13.** あなたが日常で最も「贅沢（ラグジュアリー）」だと感じる時間はどれですか？
- **A（合格）** 洗練された静かな空間で、自分の肉体や精神に負荷をかけ、極限までチューニング（最適化）している時間。
- **B** 高級なリゾートやホテルで、すべての義務や仕事から解放されて、何もせずのんびり過ごす時間。

**Q14.** 次の2つの格言のうち、あなたの美学や座右の銘に最も深く刺さるものはどちらですか？
- **A** 「置かれた場所で咲きなさい（与えられた環境を受け入れ、その中で最善を尽くす）」
- **B（合格）** 「自ら破滅せざる者、誰をも破滅させられない（己を統治できない者に、何も支配する資格はない）」

**Q15. [HARD GATE — 最終確認]** 現在のあなたの職業やビジネス環境において、自らの裁量でメニューをコントロールできない「避けられない会食」や「業務上の飲食（自社商品の試食、選択肢のない賄いなど）」は、週に5食以上存在しますか？
- **A（不合格）** はい。週に5食以上存在し、それらを自分の権限で拒否・調整することは物理的に不可能だ。
- **B（合格）** いいえ。存在しない、あるいは週4食以下であり、自分が口に運ぶものの最終決定権は100%自分が掌握している。

---

## 5. Re-take Policy

> **Confirm with client** — defaults assumed below.

| Rule | Default |
|------|---------|
| Cooldown after fail | **7 days** before re-take allowed |
| Max attempts | **2** (initial + 1 retry); 3rd attempt → permanent block + admin notify |
| Hard-gate fail (Q9/Q15) | Same cooldown applies — no shortcut |
| Retry token | New `session_token` issued; previous one marked `expired` |

Implementation: On `follow` event, check `applicants.json` for prior failed sessions by `line1_user_id`. If within cooldown, reply with "再受験は X 日後から可能です" message.

---

## 6. Data Models

### 6-1. Session Record (`storage/sessions.ndjson`)

```json
{
  "session_token": "Wxr9aB...32bytes",
  "line1_user_id": "Uxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
  "display_name": "田中 太郎",
  "created_at": "2026-05-27T10:00:00+09:00",
  "status": "registered | submitted | passed | failed | withdrawn | expired",
  "answers": {
    "q1": "A", "q2": "B", "...": "..."
  },
  "submitted_at": "2026-05-27T10:25:00+09:00",
  "result": {
    "correct": 12,
    "total": 15,
    "passed": true,
    "fail_reason": null
  },
  "result_delivered_at": "2026-05-27T10:55:00+09:00",
  "contract_document_id": "cs_doc_abc123",
  "contract_url": "https://app.cloudsign.jp/sign/...",
  "signed_at": null,
  "email": null,
  "attempts": 1
}
```

Storage: NDJSON (one JSON object per line, append-only). Replace with SQLite for production.

### 6-2. Scheduled Jobs (`storage/jobs.db` — SQLite, managed by APScheduler)

Schema auto-managed by `SQLAlchemyJobStore`. One row per pending result delivery.

### 6-3. Processed Webhook Events (`storage/processed_events.json`)

```json
{
  "event_ids": ["aaa-bbb-ccc", ...]
}
```

---

## 7. Environment Variables

Add to `.env` and `env.example`:

```env
# ── Phase 2: LINE Official Account ① (Screening) ──────────────────────────────
LINE_CHANNEL_SECRET_SCREENING=<LINE① channel secret>
LINE_CHANNEL_ACCESS_TOKEN_SCREENING=<LINE① channel access token>

# ── Admin Notification ────────────────────────────────────────────────────────
ADMIN_LINE_USER_ID=<staff admin LINE user_id>

# ── Web App ───────────────────────────────────────────────────────────────────
WEBHOOK_PORT=8000
PUBLIC_HOST=https://techlinics.example.com   # used to build test URLs
SESSION_EXPIRY_DAYS=7

# ── Result Delivery ───────────────────────────────────────────────────────────
RESULT_DELAY_MINUTES=30                       # set to 1 in dev

# ── Re-take Policy ────────────────────────────────────────────────────────────
RETAKE_COOLDOWN_DAYS=7
MAX_ATTEMPTS=2

# ── CloudSign ─────────────────────────────────────────────────────────────────
CLOUDSIGN_API_KEY=<CloudSign API key>
CONTRACT_TEMPLATE_ID=<CloudSign template document ID>
CONTRACT_EXPIRY_REMINDER_DAYS=7

# ── Storage ───────────────────────────────────────────────────────────────────
STORAGE_DIR=./storage
```

> **Variables REMOVED from v1**: `GOOGLE_APPLICATION_CREDENTIALS`, `ANTHROPIC_API_KEY`, `MIN_CHAR_COUNT`, `MIN_AI_SCORE`.

---

## 8. File Structure

```
LINE-fitness-project/
├── .env                          # extend with Phase 2 vars
├── env.example                   # extend
├── requirements.txt              # extend
│
├── phase1/                       # (move existing Phase 1 files here in cleanup)
│   └── ...
│
├── phase2/
│   ├── webhook_server.py         # Flask app, /webhook + /health
│   ├── web_app.py                # Flask blueprint, /test/<token> routes
│   ├── scoring_engine.py         # Answer-key + hard-gate logic
│   ├── result_scheduler.py       # APScheduler 30-min job
│   ├── contract_service.py       # CloudSign API
│   ├── contract_webhook.py       # /contract/webhook
│   ├── line_push.py              # LINE Push API wrapper (LINE①)
│   ├── session_store.py          # Read/write sessions.ndjson
│   ├── questions.py              # 15 questions as data + answer key
│   ├── templates/
│   │   ├── test_form.html        # 15-question form
│   │   ├── test_done.html        # "結果は30分後..." page
│   │   ├── test_expired.html
│   │   └── test_already_done.html
│   ├── static/
│   │   └── css/styles.css
│   └── config_phase2.py
│
├── storage/                      # gitignored
│   ├── sessions.ndjson
│   ├── jobs.db                   # APScheduler SQLite jobstore
│   └── processed_events.json
│
├── tests/
│   ├── test_scoring_engine.py
│   ├── test_webhook_server.py
│   └── test_web_app.py
│
└── PHASE2_REQUIREMENTS.md        # this document
```

---

## 9. New Dependencies (`requirements.txt` additions)

```
# Phase 2
flask>=3.0.0                    # Webhook server + web app
jinja2>=3.1.0                   # Templating (bundled with Flask)
sqlalchemy>=2.0.0               # APScheduler SQLite jobstore
```

> **Removed from v1**: `anthropic`, `google-cloud-vision`, `Pillow`.

For production deployment:
```
gunicorn>=21.0.0
```

---

## 10. Message Templates (LINE)

### 10-1. Welcome / Test URL (sent on `follow`)
```
🔥 TECHLINICS へようこそ。

このアカウントは、適性審査専用です。

【審査について】
全15問の選択式テスト（A/B）を
以下のURLよりご受験ください。

🔗 適性診断URL：
{test_url}

【ご注意】
・所要時間：約10分
・全問回答必須
・回答は1回のみ
・結果は受験から30分後にこちらへお送りします

覚悟はできていますか？
```

### 10-2. PASS Result (sent 30 min after submission)
```
━━━━━━━━━━━━━━━
✅ 審査結果：合格
━━━━━━━━━━━━━━━

おめでとうございます。
あなたは TECHLINICS の適性審査を通過しました。

あなたの規律性、しっかり受け取りました。
TECHLINICS の門は、あなたに開かれています。

【次のステップ】
以下のURLより電子契約書にご署名ください。
署名完了後、決済情報をお送りします。

📄 契約書URL：
{contract_url}

※URLの有効期限は7日間です。
```

### 10-3. FAIL Result (Below 70%)
```
━━━━━━━━━━━━━━━
❌ 審査結果：不合格
━━━━━━━━━━━━━━━

今回の審査は通過できませんでした。

TECHLINICS の要求する規律水準に、
現時点でのあなたは到達していないと判定されました。

【再挑戦について】
{cooldown_days}日後より、再受験が可能です。
（残り再挑戦回数：{remaining_attempts}回）

ご自身と向き合い、改めて挑戦してください。
```

### 10-4. FAIL Result (Hard Gate — Q9 or Q15)
```
━━━━━━━━━━━━━━━
❌ 審査結果：不合格
━━━━━━━━━━━━━━━

今回の審査は通過できませんでした。

特定の必須項目において、
TECHLINICS が定める絶対基準に
合致していないと判定されました。

【再挑戦について】
{cooldown_days}日後より、再受験が可能です。
```

> Do not reveal which question was the hard gate.

### 10-5. Re-take Blocked (Cooldown active)
```
再受験はまだ受け付けられません。

次回受験可能日：{next_retake_date}

それまで、自分自身と向き合ってください。
```

### 10-6. Re-take Blocked (Max attempts reached)
```
受験回数の上限に達しました。

今後の受験はできません。
```

### 10-7. Text Message Received (non-action)
```
このアカウントは適性審査専用です。

審査URL：{test_url}
よりご受験ください。
```

### 10-8. Contract Signed → Payment (Phase 3 hook)
```
✅ 契約書へのご署名が確認できました。

以下のURLより決済をお願いします。

💳 決済URL：
{payment_url}

決済完了後、専用デバイスを発送し、
会員専用LINEアカウントへご案内します。
```

### 10-9. Staff Alert (to ADMIN_LINE_USER_ID)
```
🚨 [TECHLINICS アラート]

種別: {alert_type}
ユーザー: {display_name} ({user_id})
時刻: {timestamp}
詳細: {detail}
```

---

## 11. Error Handling Matrix

| Scenario | User-Facing Behavior | Staff Alert | Status |
|----------|---------------------|-------------|--------|
| Invalid `session_token` (404) | Web page: 「不正なURLです」 | No | — |
| Expired session (>7 days) | Web page: 「URL有効期限切れ」+ guidance to re-request | No | `expired` |
| Already submitted | Web page: 「回答済み」 | No | — |
| Missing/invalid answer values | Form re-rendered with error message | No | — |
| LINE Push fails at result delivery | Retry 3x with exponential backoff. Final fail → admin alert | Yes | `result_delivery_failed` |
| CloudSign API fails | Push: 「契約準備中にエラー。担当者よりご連絡します。」 | Yes | `contract_error` |
| Server crash with pending jobs | APScheduler reloads from SQLite, fires immediately if `run_at` passed | No | — |
| Webhook signature invalid | 403, no reply | No | — |
| Max attempts reached | §10-6 message | Yes (info) | `permanently_blocked` |

---

## 12. Testing Strategy

### 12-1. Unit Tests
- `test_scoring_engine.py`:
  - All correct (15/15) → pass
  - 11/15 with no hard gate → pass
  - 10/15 → fail (below threshold)
  - 14/15 with Q9=B → fail (hard gate, even with high score)
  - 14/15 with Q15=A → fail (hard gate)
  - 11/15 with Q9=B → fail (hard gate beats threshold)

### 12-2. Integration Tests
- `test_webhook_server.py`: signature verification, follow → session creation, duplicate event guard
- `test_web_app.py`: GET/POST flow, expired token handling, double-submit prevention

### 12-3. End-to-End Test Mode
Add `MOCK_PHASE2=true` env var:
- Skip CloudSign → return dummy URL `https://example.com/mock-contract`
- Set `RESULT_DELAY_MINUTES=1` → fast result delivery for local testing

### 12-4. Local Webhook Testing
- `ngrok http 8000` → register HTTPS URL in LINE Developers Console (LINE① channel)
- Test from real LINE app

---

## 13. Implementation Order

| # | Task | Dependency |
|---|------|------------|
| 1 | Project scaffold: `phase2/` dir, Flask app skeleton, `/health` | — |
| 2 | LINE signature verification + `follow` event handler | 1 |
| 3 | `session_store.py` + `questions.py` (data) | — |
| 4 | Web app: `GET /test/<token>` (render form) | 3 |
| 5 | Web app: `POST /test/<token>/submit` + `scoring_engine.py` | 3, 4 |
| 6 | `test_done.html` completion page | 4 |
| 7 | `result_scheduler.py` with persistent jobstore | 5 |
| 8 | LINE Push wrapper + result delivery messages (§10-2, 10-3, 10-4) | 7 |
| 9 | Re-take policy: cooldown + max attempts logic | 8 |
| 10 | `contract_service.py` + CloudSign integration | 8 |
| 11 | `contract_webhook.py` for completion events | 10 |
| 12 | Error matrix coverage + admin alerts | 1–11 |
| 13 | Unit + integration tests | parallel with 1–11 |
| 14 | E2E test with ngrok + real LINE① | 1–13 |
| 15 | Deploy + configure LINE webhook URL in console | 14 |

---

## 14. Open Questions (Requires Client Decision)

| # | Question | Impact |
|---|----------|--------|
| Q1 | **Hard gates confirmation**: Are Q9 and Q15 absolute disqualifiers (immediate FAIL even with 14/15 total)? Or do they count only toward the 11/15 threshold? | Scoring engine logic |
| Q2 | **Re-take policy**: Confirm `RETAKE_COOLDOWN_DAYS=7` and `MAX_ATTEMPTS=2`. | Re-take handler |
| Q3 | **Hard-gate failure cooldown**: Should hard-gate fails be **permanently blocked** (1 attempt only) vs same retry policy? | Re-take handler |
| Q4 | **Q15 nuance**: It is the only question that asks about *current life situation* (>5 forced meals/week), not values. Is the intent to permanently exclude such people, or allow re-take after job change? | Re-take handler |
| Q5 | **「クラウドワークス」typo**: Confirm this means **CloudSign（クラウドサイン）**. | Contract integration |
| Q6 | **Payment service**: Stripe confirmed for Phase 3? Or PAY.JP / other? | Phase 3 prep |
| Q7 | **Email collection point**: Captured during CloudSign signing (most natural), correct? | Identity tracking |
| Q8 | **Web app hosting**: Same server as webhook (Flask) — or separate domain for branding (e.g., `test.techlinics.com`)? | Infrastructure |
| Q9 | **30-min delay tunable**: Always exactly 30 min, or random within 25–35 min for realism? | Result scheduler |
| Q10 | **Mobile UX**: Test form must work on smartphones (assumed). Tablet/PC also supported? | Web app design |
| Q11 | **Branding assets**: Logo, color palette, font for the test page — provided by client? | Web app design |
| Q12 | **Project rename**: Codebase, README, env var names — should we rename from `LINE-fitness-project` to `techlinics`? | Repo organization |
| Q13 | **LINE rich menu**: Set up the screening LINE① rich menu in this phase, or later? | Phase 2 scope |
| Q14 | **Result delivery if user blocks LINE within 30 min**: Just log and move on, or send email fallback? | Edge case |
| Q15 | **Analytics**: Track LP→follow→test-start→test-submit→pass funnel for CVR optimization? | Logging |
