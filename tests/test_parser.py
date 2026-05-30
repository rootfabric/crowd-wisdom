from backend.parser import extract_agent_json, normalize_agent_json


def test_extract_plain_json():
    raw = '{"choice":"B","confidence":0.7,"reasoning":"Because.","key_factors":["a","b"]}'
    payload = extract_agent_json(raw)
    assert payload["choice"] == "B"


def test_extract_json_from_markdown_fence():
    raw = '```json\n{"choice":"A","confidence":0.5,"reasoning":"Ok","key_factors":["x"]}\n```'
    payload = extract_agent_json(raw)
    assert payload["choice"] == "A"


def test_extract_nested_json_event():
    raw = '{"type":"message","data":{"content":"{\\"choice\\":\\"C\\",\\"confidence\\":0.8,\\"reasoning\\":\\"Ok\\",\\"key_factors\\":[\\"x\\"]}"}}'
    payload = extract_agent_json(raw)
    assert payload["choice"] == "C"


def test_normalize_agent_json():
    payload = {"choice": "B)", "confidence": "0.91", "reasoning": "Reason", "key_factors": ["one", "two"]}
    label, confidence, reasoning, factors, normalized = normalize_agent_json(payload, {"A": "first", "B": "second"})
    assert label == "B"
    assert confidence == 0.91
    assert reasoning == "Reason"
    assert factors == ["one", "two"]
    assert normalized == "second"
