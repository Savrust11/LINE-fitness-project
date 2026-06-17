"""
messages.py - LINE message text templates (Japanese, per spec §10).
"""

from datetime import datetime


def welcome(test_url: str) -> str:
    return (
        "🔥 TECHLINICS へようこそ。\n\n"
        "このアカウントは、適性審査専用です。\n\n"
        "【審査について】\n"
        "全15問の選択式テスト（A/B）を\n"
        "以下のURLよりご受験ください。\n\n"
        f"🔗 適性診断URL：\n{test_url}\n\n"
        "【ご注意】\n"
        "・所要時間：約10分\n"
        "・全問回答必須\n"
        "・回答は1回のみ\n"
        "・結果は受験から30分後にこちらへお送りします\n\n"
        "覚悟はできていますか？"
    )


def pass_result(contract_url: str) -> str:
    return (
        "━━━━━━━━━━━━━━━\n"
        "✅ 審査結果:合格\n"
        "━━━━━━━━━━━━━━━\n\n"
        "おめでとうございます。\n"
        "あなたは TECHLINICS の適性審査を通過しました。\n\n"
        "あなたの規律性、しっかり受け取りました。\n"
        "TECHLINICS の門は、あなたに開かれています。\n\n"
        "【次のステップ】\n"
        "以下のURLより電子契約書にご署名ください。\n"
        "署名完了後、決済情報をお送りします。\n\n"
        f"📄 契約書URL:\n{contract_url}\n\n"
        "※URLの有効期限は7日間です。"
    )


def fail_below_threshold(cooldown_days: int, remaining_attempts: int) -> str:
    return (
        "━━━━━━━━━━━━━━━\n"
        "❌ 審査結果:不合格\n"
        "━━━━━━━━━━━━━━━\n\n"
        "今回の審査は通過できませんでした。\n\n"
        "TECHLINICS の要求する規律水準に、\n"
        "現時点でのあなたは到達していないと判定されました。\n\n"
        "【再挑戦について】\n"
        f"{cooldown_days}日後より、再受験が可能です。\n"
        f"(残り再挑戦回数:{remaining_attempts}回)\n\n"
        "ご自身と向き合い、改めて挑戦してください。"
    )


def fail_hard_gate(cooldown_days: int) -> str:
    return (
        "━━━━━━━━━━━━━━━\n"
        "❌ 審査結果:不合格\n"
        "━━━━━━━━━━━━━━━\n\n"
        "今回の審査は通過できませんでした。\n\n"
        "特定の必須項目において、\n"
        "TECHLINICS が定める絶対基準に\n"
        "合致していないと判定されました。\n\n"
        "【再挑戦について】\n"
        f"{cooldown_days}日後より、再受験が可能です。"
    )


def retake_blocked_cooldown(next_retake_date: str) -> str:
    return (
        "再受験はまだ受け付けられません。\n\n"
        f"次回受験可能日:{next_retake_date}\n\n"
        "それまで、自分自身と向き合ってください。"
    )


def retake_blocked_max() -> str:
    return (
        "受験回数の上限に達しました。\n\n"
        "今後の受験はできません。"
    )


def text_received_guidance(test_url: str) -> str:
    return (
        "このアカウントは適性審査専用です。\n\n"
        f"審査URL:{test_url}\n"
        "よりご受験ください。"
    )


def payment_url(payment_url: str) -> str:
    return (
        "✅ 契約書へのご署名が確認できました。\n\n"
        "以下のURLより決済をお願いします。\n\n"
        f"💳 決済URL:\n{payment_url}\n\n"
        "決済完了後、専用デバイスを発送し、\n"
        "会員専用LINEアカウントへご案内します。"
    )


def admin_alert(alert_type: str, display_name: str, user_id: str, detail: str) -> str:
    ts = datetime.now().isoformat()
    return (
        "🚨 [TECHLINICS アラート]\n\n"
        f"種別: {alert_type}\n"
        f"ユーザー: {display_name} ({user_id})\n"
        f"時刻: {ts}\n"
        f"詳細: {detail}"
    )
