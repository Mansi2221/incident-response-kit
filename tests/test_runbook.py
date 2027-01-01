from triage.runbook import Runbook, RunbookStep, StepStatus, generate_runbook


def test_generate_known_playbook():
    rb = generate_runbook("model_latency_spike", "P1")
    assert rb.severity == "P1"
    assert len(rb.steps) > 0
    assert rb.steps[0].status == StepStatus.PENDING


def test_generate_unknown_playbook():
    rb = generate_runbook("nonexistent", "P3")
    assert len(rb.steps) == 0


def test_estimated_time():
    rb = Runbook(title="test", severity="P2")
    rb.add_step("step 1", estimated_minutes=5)
    rb.add_step("step 2", estimated_minutes=10)
    assert rb.estimated_time() == 15


def test_skipped_not_counted_in_eta():
    rb = Runbook(title="test", severity="P2")
    s1 = rb.add_step("step 1", estimated_minutes=5)
    rb.add_step("step 2", estimated_minutes=10)
    s1.status = StepStatus.SKIPPED
    assert rb.estimated_time() == 10


def test_progress():
    rb = Runbook(title="test", severity="P2")
    s1 = rb.add_step("step 1")
    rb.add_step("step 2")
    assert rb.progress()["pct"] == 0
    s1.status = StepStatus.DONE
    assert rb.progress()["pct"] == 50


def test_to_markdown():
    rb = generate_runbook("cost_runaway", "P1")
    md = rb.to_markdown()
    assert "# Runbook:" in md
    assert "**Severity:** P1" in md
    assert "Step 1" in md


def test_commands_in_runbook():
    rb = generate_runbook("model_latency_spike", "P0")
    has_commands = any(len(s.commands) > 0 for s in rb.steps)
    assert has_commands


def test_all_templates_generate():
    from triage.runbook import RUNBOOK_TEMPLATES
    for name in RUNBOOK_TEMPLATES:
        rb = generate_runbook(name, "P2")
        assert len(rb.steps) > 0
