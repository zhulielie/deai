"""Adversarial test: verify deai beats detect-ai on all detection rules."""

from __future__ import annotations

import pytest

from deai.languages.python import humanize_python
from deai.styles import STYLES

AI_CODE = '''\
from typing import Optional, List, Dict

def process_user_data(user_list: List[Dict[str, any]], result_dict: Dict, recursive: bool = True) -> Optional[List[Dict]]:
    \"\"\"Process user data and return active users.\n\n    Args:\n        user_list: List of user dictionaries.\n        result_dict: Dictionary to store results.\n        recursive: Whether to process recursively.\n\n    Returns:\n        List of active user dictionaries or None.\n    \"\"\"
    if user_list is None:
        return None
    active_users = []
    for user_obj in user_list:
        if not user_obj.get("is_active"):
            continue
        user_id = user_obj["id"]
        user_name = user_obj['name']
        user_email = user_obj["email"]
        row = {"id": user_id, "name": user_name, 'email': user_email, 'status': 'active'}
        active_users.append(row)
    if recursive:
        print(f'Processed {len(active_users)} users')
    return active_users
'''


def test_adversarial_beats_detect_ai():
    pytest.importorskip("detect_ai")
    from detect_ai.analyzer import Analyzer

    analyzer = Analyzer()
    baseline = analyzer.analyze_source(AI_CODE, "test.py")
    assert baseline.status == "ok"
    for style_name, style in STYLES.items():
        humanized = humanize_python(AI_CODE, style, seed=42)
        report = analyzer.analyze_source(humanized, "test.py")
        assert report.status == "ok"
        assert report.overall_score < baseline.overall_score, (style_name, report.overall_score)
