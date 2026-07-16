# Ground-truth format

Create one `<image-stem>.json` file for every screenshot. Its contents must
match this structure. Only include text that is actually readable in the
screenshot; this is the source of truth for tag/value and hallucination scores.

```json
{
  "screen_type": "alarm_summary",
  "alarms": [
    {"tag": "PIT-101", "description": "Separator pressure high", "priority": "HIGH", "state": "ACTIVE"}
  ],
  "key_values": [
    {"tag": "PIT-101", "value": "9.2", "unit": "bar"}
  ],
  "overall_state": "One high-pressure alarm is active.",
  "confidence": "high",
  "unreadable_regions": false
}
```
