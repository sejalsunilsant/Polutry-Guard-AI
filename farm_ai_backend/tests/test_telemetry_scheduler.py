import os
import sys
import unittest
from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock, patch

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import scheduler
from services.thingspeak_service import ThingSpeakService
from data import supabase_client
from rag import live_context


class _FakeResponse:
    def __init__(self, data):
        self.data = data


class _FakeTableQuery:
    def __init__(self, table_name, handler):
        self.table_name = table_name
        self.handler = handler
        self.op = "select"
        self.payload = None
        self.filters = []

    def select(self, *args, **kwargs):
        self.op = "select"
        return self

    def insert(self, payload):
        self.op = "insert"
        self.payload = payload
        return self

    def delete(self):
        self.op = "delete"
        return self

    def eq(self, col, val):
        self.filters.append(("eq", col, val))
        return self

    def in_(self, col, vals):
        self.filters.append(("in", col, vals))
        return self

    def gte(self, col, val):
        self.filters.append(("gte", col, val))
        return self

    def lte(self, col, val):
        self.filters.append(("lte", col, val))
        return self

    def order(self, *args, **kwargs):
        return self

    def limit(self, *args, **kwargs):
        return self

    def execute(self):
        return self.handler(self.table_name, self.op, self.filters, self.payload)


class _FakeSupabase:
    def __init__(self, handler):
        self.handler = handler
        self.storage = MagicMock()

    def table(self, name):
        return _FakeTableQuery(name, self.handler)


class TestTelemetrySchedulerAndCleanup(unittest.TestCase):
    def test_clean_and_parse_ts_normalizes_to_utc(self):
        dt_z = scheduler.clean_and_parse_ts("2026-12-02T14:36:21Z")
        self.assertEqual(dt_z, datetime(2026, 12, 2, 14, 36, 21, tzinfo=timezone.utc))

        dt_ist = scheduler.clean_and_parse_ts("2026-12-02T01:00:00+05:30")
        self.assertEqual(dt_ist, datetime(2026, 12, 1, 19, 30, 0, tzinfo=timezone.utc))

        dt_naive = scheduler.clean_and_parse_ts("2026-12-02 10:00:00")
        self.assertEqual(dt_naive, datetime(2026, 12, 2, 10, 0, 0, tzinfo=timezone.utc))

    def test_thingspeak_maps_temprature_typo_and_nh3_unicode(self):
        channel_info = {
            "field2": "Temprature",
            "field4": "Humidity",
            "field5": "NH₃ (PPM)",
        }
        feed = {
            "field2": "28.5",
            "field4": "61.0",
            "field5": "4.2",
        }
        parsed = ThingSpeakService.parse_and_map_feed(channel_info, feed)
        self.assertEqual(parsed["temperature"], "28.5")
        self.assertEqual(parsed["humidity"], "61.0")
        self.assertEqual(parsed["ammonia"], "4.2")

    def test_ingest_once_does_not_advance_cursor_on_save_error(self):
        feeds = [
            {"entry_id": 1, "created_at": "2026-12-02T14:00:00Z", "field1": "27.0", "field2": "60.0", "field3": "4.0"},
            {"entry_id": 2, "created_at": "2026-12-02T14:01:00Z", "field1": "27.5", "field2": "61.0", "field3": "4.1"},
        ]
        feed_data = {"channel": {"field1": "Temprature", "field2": "Humidity", "field3": "NH₃ (PPM)"}, "feeds": feeds}

        with patch.object(scheduler, "get_devices_with_thingspeak", return_value=[{"id": "ESP32-01", "farm_id": "farm_1", "thingspeak_channel_id": "3459331", "thingspeak_read_api_key": "key"}]), \
             patch.object(ThingSpeakService, "fetch_latest_feed", return_value=feed_data), \
             patch.object(scheduler, "get_last_telemetry", return_value={"created_at": "2026-12-02T13:59:00+00:00"}), \
             patch.object(scheduler, "save_telemetry", side_effect=[{"status": "error", "message": "db down"}, {"status": "success", "data": [{"id": 99}]}]) as mock_save:
            scheduler.ingest_once()
            self.assertEqual(mock_save.call_count, 2)

    def test_safe_cleanup_skips_gap_day_without_warning(self):
        def handler(table_name, op, filters, payload):
            if table_name == "sensor_telemetry" and op == "select":
                return _FakeResponse([])
            raise AssertionError(f"Unexpected query: {table_name} {op}")

        with patch.object(supabase_client, "supabase", _FakeSupabase(handler)):
            res = supabase_client.safe_cleanup_telemetry("ESP32-01", "2026-11-23", "2026-11-23T00:00:00+00:00", "2026-11-23T23:59:59+00:00")
            self.assertTrue(res)

    def test_safe_cleanup_warns_when_raw_rows_exist_without_daily_agg(self):
        def handler(table_name, op, filters, payload):
            if table_name == "sensor_telemetry" and op == "select":
                return _FakeResponse([{"id": 10, "sound_url": None, "image_url": None}])
            if table_name == "daily_telemetry" and op == "select":
                return _FakeResponse([])
            raise AssertionError(f"Unexpected query: {table_name} {op}")

        with patch.object(supabase_client, "supabase", _FakeSupabase(handler)):
            res = supabase_client.safe_cleanup_telemetry("ESP32-01", "2026-11-23", "2026-11-23T00:00:00+00:00", "2026-11-23T23:59:59+00:00")
            self.assertFalse(res)

    def test_safe_cleanup_detects_rls_blocked_zero_delete(self):
        def handler(table_name, op, filters, payload):
            if table_name == "sensor_telemetry" and op == "select":
                return _FakeResponse([{"id": 10, "sound_url": None, "image_url": None}])
            if table_name == "daily_telemetry" and op == "select":
                return _FakeResponse([{"id": 1}])
            if table_name == "sensor_telemetry" and op == "delete":
                return _FakeResponse([])
            raise AssertionError(f"Unexpected query: {table_name} {op}")

        with patch.object(supabase_client, "supabase", _FakeSupabase(handler)):
            res = supabase_client.safe_cleanup_telemetry("ESP32-01", "2026-10-09", "2026-10-09T00:00:00+00:00", "2026-10-09T23:59:59+00:00")
            self.assertFalse(res)

    def test_aggregate_and_cleanup_once_skips_gap_day_cleanup(self):
        today_utc = datetime.now(timezone.utc).date()
        oldest_day = today_utc - timedelta(days=10)
        oldest_ts = datetime.combine(oldest_day, datetime.min.time(), tzinfo=timezone.utc).isoformat()
        inserted_daily = []

        def handler(table_name, op, filters, payload):
            if table_name == "sensor_telemetry" and op == "select":
                gte_vals = [v for k, col, v in filters if k == "gte" and col == "created_at"]
                if not gte_vals:
                    return _FakeResponse([{"created_at": oldest_ts}])
                if gte_vals[0].startswith(oldest_day.isoformat()):
                    return _FakeResponse([{"temperature": 27.0, "humidity": 60.0, "ammonia": None, "batch_id": "B1"}])
                return _FakeResponse([])
            if table_name == "daily_telemetry" and op == "select":
                return _FakeResponse([])
            if table_name == "daily_telemetry" and op == "insert":
                inserted_daily.append(payload)
                return _FakeResponse([payload])
            raise AssertionError(f"Unexpected query: {table_name} {op}")

        fake_sb = _FakeSupabase(handler)
        with patch.object(scheduler, "supabase", fake_sb), \
             patch.object(scheduler, "get_devices_with_thingspeak", return_value=[{"id": "ESP32-01"}]), \
             patch.object(scheduler, "safe_cleanup_telemetry") as mock_cleanup:
            scheduler.aggregate_and_cleanup_once(retention_days=7)

        self.assertEqual(len(inserted_daily), 1)
        self.assertEqual(inserted_daily[0]["date"], oldest_day.isoformat())
        self.assertEqual(inserted_daily[0]["ammonia_avg"], 0.0)
        # Only oldest_day had raw rows; the remaining 9 gap days must not trigger cleanup warnings
        mock_cleanup.assert_called_once()
        self.assertEqual(mock_cleanup.call_args[0][1], oldest_day.isoformat())

    def test_live_context_daily_fallback_uses_schema_columns(self):
        def handler(table_name, op, filters, payload):
            if table_name == "devices":
                return _FakeResponse([{"id": "ESP32-01"}])
            if table_name == "sensor_telemetry":
                return _FakeResponse([])
            if table_name == "daily_telemetry":
                return _FakeResponse([{"temp_avg": 28.5, "hum_avg": 63.0, "ammonia_avg": 5.2, "date": "2026-12-01"}])
            return _FakeResponse([])

        with patch.object(supabase_client, "supabase", _FakeSupabase(handler)):
            live, prev, status = live_context._fetch_telemetry_status("farm_1")
            self.assertIsNone(live)
            self.assertEqual(status, "PREVIOUS")
            self.assertEqual(prev["temperature"], 28.5)
            self.assertEqual(prev["humidity"], 63.0)
            self.assertEqual(prev["ammonia"], 5.2)

    def test_ensure_storage_bucket_skips_create_when_list_succeeds(self):
        fake_sb = _FakeSupabase(lambda *args: _FakeResponse([]))
        fake_sb.storage.get_bucket.side_effect = Exception("404 Bucket not found")
        fake_sb.storage.from_.return_value.list.return_value = [{"name": "audio"}]

        with patch.object(supabase_client, "supabase", fake_sb):
            ok = supabase_client.ensure_storage_bucket("poultry-media", public=True)
            self.assertTrue(ok)
            fake_sb.storage.create_bucket.assert_not_called()

    def test_ensure_storage_bucket_passes_options_keyword(self):
        fake_sb = _FakeSupabase(lambda *args: _FakeResponse([]))
        fake_sb.storage.get_bucket.side_effect = Exception("404 Bucket not found")
        fake_sb.storage.from_.return_value.list.side_effect = Exception("404 Bucket not found")

        with patch.object(supabase_client, "supabase", fake_sb):
            ok = supabase_client.ensure_storage_bucket("poultry-media", public=True)
            self.assertTrue(ok)
            fake_sb.storage.create_bucket.assert_called_once_with("poultry-media", options={"public": True})


if __name__ == "__main__":
    unittest.main()
