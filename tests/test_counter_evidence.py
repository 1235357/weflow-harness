"""Missing observations must not be converted to successful measurements."""
import pytest
from weflow.rsi.reconciler import ClosedLoopRSIReconciler as Reconciler


@pytest.mark.parametrize("bad", [True, False, 0.2, 1.5, -1, None, [], {}, "n/a", "2" * 5000])
def test_invalid_counter_leaves_affected_proposal_open(bad):
    items = [{"dedupe_key": "rsi_" + key} for key in (
        "loopforge_prescriptions_review", "grass_schedule_self_heal",
        "wechat_popout_window_needed", "wallmock_issue17_4k_separation",
        "agentcontinue_worker_relay_federation", "systemd_unit_recovery")]
    record = Reconciler.reconcile(items, dict(
        loopforge_pending_prescriptions=bad, grass_health_ok=True,
        grass_recent_schedule_fails=bad, grass_recent_schedule_runs=3,
        wechat_window_found=True, wechat_popout_count=bad,
        wallmock_manifests_count=bad, federated_agents_online=bad,
        failed_systemd_units=[]))
    assert record["remaining_open"] == items[:-1]
    assert record["reconciled_count"] == 1


def test_report_follows_the_signals():
    check = Reconciler.PREDICATES
    assert check["rsi_grass_schedule_self_heal"](dict(
        grass_health_ok=True, grass_recent_schedule_runs="3", grass_recent_schedule_fails="0"))
    assert "GB" not in check["rsi_node15_aigc_worker_blueprint"](dict(node15_worker_online=True))
    assert "messages_sent" not in check["rsi_b2b_hongmeiren_crm_pulse"](dict(
        b2b_crm_pulse_fresh=True, b2b_crm_pulse_approval_gated=True, b2b_crm_pulse_rbac_isolated=True))
