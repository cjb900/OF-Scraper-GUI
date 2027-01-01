"""Shared user-facing auth failure messages (Test Credentials / model load)."""
from __future__ import annotations


def wrong_user_help_message(*, detail: str = "") -> str:
    """User-facing text for OnlyFans 301 Wrong user / sess↔auth_id mismatch."""
    return (
        "OnlyFans rejected the session (“Wrong user”, code 301).\n\n"
        "What this usually means:\n"
        "• sess and auth_id are not from the same logged-in browser session\n"
        "• the session was invalidated (including after an earlier Wrong user)\n"
        "• auth_uid is required for 2FA but missing, or was copied from a different login\n\n"
        "How to fix:\n"
        "1. Log into OnlyFans in your browser on this computer.\n"
        "2. Re-import cookies (Zen/Firefox Import, or System/App Browser login),\n"
        "   OR copy sess + auth_id (+ auth_uid* if present) + User-Agent + x-bc\n"
        "   from the SAME Network request (Help → Auth Issues → manual copy).\n"
        "3. Click Save, then Test Credentials again.\n"
        "4. If it still fails, try Configuration → Advanced → Dynamic Mode,\n"
        "   and see Help → Auth Issues.\n"
        f"{detail}"
    )


def age_verification_help_message(*, detail: str = "") -> str:
    """User-facing text for OnlyFans code 117: age verification not finished."""
    return (
        "OnlyFans has not finished verifying your age (code 117).\n\n"
        "In some countries OnlyFans asks you to verify your age after you log in.\n"
        "Cookies captured before that step is finished are rejected.\n\n"
        "How to fix:\n"
        "1. Log into OnlyFans in your browser on this computer and finish the\n"
        "   age verification.\n"
        "2. Copy sess + auth_id (+ auth_uid* if present) + User-Agent + x-bc\n"
        "   by hand from the SAME Network request, after the verification\n"
        "   (Help → Auth Issues → manual copy).\n"
        "   Import Cookies and the System/App Browser login don't pick up the\n"
        "   verified session.\n"
        "3. Click Save, then Test Credentials again.\n"
        f"{detail}"
    )


def extract_of_error(exc) -> tuple[int | None, str | None, str]:
    """Return (code, message, detail_suffix) from an HTTP-ish exception if possible."""
    of_code = None
    of_message = None
    detail = ""
    resp = getattr(exc, "response", None)
    if resp is None:
        return of_code, of_message, detail
    try:
        resp_json = resp.json()
        err_obj = resp_json.get("error", {}) if isinstance(resp_json, dict) else {}
        if isinstance(err_obj, dict):
            of_code = err_obj.get("code")
            of_message = err_obj.get("message", "")
            if of_message or of_code is not None:
                detail = f"\n\nOnlyFans Server Response: {of_message} (code {of_code})"
                return of_code, of_message, detail
    except Exception:
        pass
    try:
        resp_text = getattr(resp, "text", None) or ""
        if resp_text:
            detail = f"\n\nServer Response: {str(resp_text)[:200]}"
    except Exception:
        pass
    return of_code, of_message, detail


def is_wrong_user_failure(exc=None, of_code=None, of_message=None, text: str | None = None) -> bool:
    msg = str(exc or text or "").lower()
    if of_code == 301:
        return True
    if of_message and "wrong user" in str(of_message).lower():
        return True
    if "wrong user" in msg:
        return True
    # me.scrape_user() can raise TypeError when /users/me returns null/empty JSON
    if isinstance(exc, TypeError) and "not subscriptable" in msg:
        return True
    if "empty or invalid profile" in msg or "invalid profile response" in msg:
        return True
    if "not subscriptable" in msg and "nonetype" in msg:
        return True
    return False


def format_cred_test_failure(exc) -> str:
    """Turn credential-test exceptions into actionable GUI text."""
    problem = network_problem_message(exc)
    if problem:
        return network_problem_help_message(problem)
    of_code, of_message, detail = extract_of_error(exc)
    if is_wrong_user_failure(exc, of_code, of_message):
        return wrong_user_help_message(detail=detail)
    if str(of_code) == "117":
        return age_verification_help_message(detail=detail)

    msg = str(exc)
    if "401" in msg or "unauthorized" in msg.lower():
        return (
            "Auth error — session may be expired or invalid.\n\n"
            "Re-import credentials from a logged-in browser, Save, then Test again.\n"
            "See Help → Auth Issues for Import / Login / manual copy steps."
            f"{detail}\n\nDetail: {msg}"
        )
    return (
        "Could not verify credentials against OnlyFans.\n\n"
        f"{msg}{detail}\n\n"
        "Check Authentication fields, then Help → Auth Issues "
        "(Wrong user / sess and auth_id mismatch, Dynamic Mode, SSL Verify)."
    )


def model_load_failure_dialog_text(detail=None) -> tuple[str, str | None]:
    """Main + optional detailed text for Unable to Load Models dialogs."""
    detail_s = str(detail).strip() if detail else ""
    if USER_LIST_PROBLEM_PREFIX in detail_s:
        problem = detail_s.split(USER_LIST_PROBLEM_PREFIX, 1)[1]
        return (
            "Unable to get list of models: the User Lists filter on the first "
            "page found no creators.\n\n"
            f"{problem}\n\n"
            "User Lists takes the names of lists you made on OnlyFans. Leave it "
            "empty to load all your subscriptions. To load only certain creators, "
            "start the GUI with -u (for example: ofscraper --gui -u name1,name2).",
            detail_s,
        )
    if CREATORS_NOT_FOUND_PREFIX in detail_s:
        names = detail_s.split(CREATORS_NOT_FOUND_PREFIX, 1)[1]
        return (
            "None of the creators named on the command line (-u) were found:\n"
            f"{names}\n\n"
            "Check the spelling, and that you can open their pages on the site. "
            "To pick from all your subscriptions instead, click "
            "Load All Subscriptions on the Areas page, or start the GUI without -u.",
            detail_s,
        )
    if NETWORK_PROBLEM_PREFIX in detail_s:
        problem = detail_s.split(NETWORK_PROBLEM_PREFIX, 1)[1]
        return (
            "Unable to get list of models: this is a network or server "
            "problem, not a problem with your auth.\n\n"
            f"{problem}\n\n"
            "Check your connection or VPN, then click Retry.",
            detail_s,
        )
    if detail_s and is_wrong_user_failure(text=detail_s):
        return (
            "Unable to get list of models — OnlyFans rejected the session "
            "(“Wrong user”).\n\n"
            "Usually sess and auth_id are not from the same login, the session "
            "was invalidated, or auth_uid is needed for 2FA.\n\n"
            "Open Authentication → re-import or copy cookies from one Network "
            "request → Save → Test Credentials.\n"
            "Help / README → Auth Issues has the full steps.",
            detail_s,
        )
    main = (
        "Unable to get list of models.\n"
        "Please check your auth information.\n\n"
        "If your auth is correct and the issue persists, try "
        "Configuration → Advanced:\n"
        "• change Dynamic Mode, and/or\n"
        "• set SSL Verify to false "
        "(helps some TLS/cert proxy setups; less secure).\n\n"
        "For “Wrong user” / sess and auth_id mismatch, see Help → Auth Issues."
    )
    return main, (detail_s or None)


# Marks a model-list failure that is a network or server problem: the model
# list worker hands its error to the page as text.
NETWORK_PROBLEM_PREFIX = "Network or server problem: "
# Marks a model-list failure where the User Lists names loaded no creators
USER_LIST_PROBLEM_PREFIX = "User list problem: "
# Marks a model-list failure where none of the -u names found a creator
CREATORS_NOT_FOUND_PREFIX = "No creators found for: "
# Test Credentials result when the credentials couldn't be checked at all
CRED_TEST_UNAVAILABLE = "unavailable"


def network_problem_message(exc) -> str | None:
    """The reason, if exc is a network, server or dynamic-rule problem
    rather than rejected auth; else None."""
    try:
        from ofscraper.data.api.init import unavailable_message

        return unavailable_message(exc)
    except Exception:
        return None


def network_problem_help_message(problem: str) -> str:
    return (
        "Couldn't check the credentials: this is a network or server problem, "
        "not a problem with your auth.\n\n"
        f"{problem}\n\n"
        "Check your connection or VPN, then Test Credentials again. If it "
        "keeps failing, try another Dynamic Mode under Configuration → Advanced."
    )


def cred_test_timeout() -> tuple:
    """(result, text) when the model list didn't arrive during Test Credentials:
    OnlyFans not answering says nothing about the credentials."""
    return CRED_TEST_UNAVAILABLE, network_problem_help_message(
        "Timed out waiting for model list — OnlyFans did not respond in 45 s."
    )


def cred_test_failure(exc) -> tuple:
    """(result, text) for a Test Credentials failure. result is
    CRED_TEST_UNAVAILABLE when the credentials couldn't be checked, else False."""
    result = CRED_TEST_UNAVAILABLE if network_problem_message(exc) else False
    return result, format_cred_test_failure(exc)
