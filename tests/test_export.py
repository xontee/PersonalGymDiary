"""Экспорт JSON/CSV/XLSX — только данные текущего пользователя."""

from __future__ import annotations

import csv
import json

from openpyxl import load_workbook


async def _seed_two_users_with_results(services):
    await services.registration.register(1, first_name="A")
    await services.registration.register(2, first_name="B")
    for uid in (1, 2):
        program = await services.programs.get_active(uid)
        workout = program.sorted_workouts()[0]
        slot = workout.exercises[0]
        session = await services.workouts.start_session(uid, program.id, workout.id)
        await services.workouts.record_result(
            uid, session.id, slot.slot_id, set_number=1, weight_kg=70 + uid, reps=10,
            note=f"заметка {uid}",
        )
        await services.workouts.complete_session(uid, session.id)


async def test_json_export_only_own_data(services):
    await _seed_two_users_with_results(services)
    export = await services.exports.export_json(1)
    payload = json.loads(export.path.read_text(encoding="utf-8"))
    assert payload["export_version"] == 1
    assert payload["user"]["user_id"] == 1
    # В экспорте нет данных пользователя 2.
    assert all(e["user_id"] == 1 for e in payload["exercises"])
    assert all(s["user_id"] == 1 for s in payload["sessions"])
    assert all(r["user_id"] == 1 for r in payload["results"])
    assert payload["results"], "должны быть результаты"


async def test_csv_export_rows(services):
    await _seed_two_users_with_results(services)
    export = await services.exports.export_csv(1)
    raw = export.path.read_bytes()
    assert raw[:3] == b"\xef\xbb\xbf"  # BOM для Excel
    rows = list(csv.reader(export.path.read_text(encoding="utf-8-sig").splitlines(), delimiter=";"))
    assert rows[0][0] == "Дата"
    # Одна строка на результат + заголовок.
    assert len(rows) == 1 + len(await services.results.list_all(1))


async def test_xlsx_export_sheets(services):
    await _seed_two_users_with_results(services)
    export = await services.exports.export_xlsx(1)
    workbook = load_workbook(export.path)
    assert set(["Тренировки", "Результаты", "Упражнения", "Программы"]) <= set(workbook.sheetnames)
    # Кириллица читается корректно.
    ws = workbook["Результаты"]
    names = {row[2].value for row in ws.iter_rows(min_row=2)}
    assert any(name and name.strip() for name in names)


async def test_export_isolation_results_count(services):
    await _seed_two_users_with_results(services)
    export = await services.exports.export_json(2)
    payload = json.loads(export.path.read_text(encoding="utf-8"))
    assert payload["user"]["user_id"] == 2
    # Только свои результаты.
    assert all(r["user_id"] == 2 for r in payload["results"])
