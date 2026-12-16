from __future__ import annotations

import pytest
from asgiref.sync import async_to_sync
from django.contrib.auth import get_user_model
from django_ai_sdk.permissions import Operation, WorkflowDefaultPermission
from django_ai_sdk.workflows.models import WorkflowRun

from studio.permissions import StudioWorkflowPermission


@pytest.mark.django_db
def test_an_approver_can_decide_on_their_own_run_in_the_studio() -> None:
    approver = get_user_model().objects.create_superuser(email="approver@example.com", password="x")
    own_run = WorkflowRun(user_id=approver.pk, started_by_id=approver.pk)

    def allowed(permission) -> bool:
        return async_to_sync(permission.has_object_permission)(
            approver, Operation.APPROVE_WORKFLOW, own_run
        )

    assert allowed(StudioWorkflowPermission())
    assert not allowed(WorkflowDefaultPermission())


@pytest.mark.django_db(transaction=True)
def test_an_approver_sees_their_own_waiting_run_in_the_studio_inbox() -> None:
    from django.utils import timezone
    from django_ai_sdk.workflows.models import StepRun
    from django_ai_sdk.workflows.services import list_workflow_approvals

    approver = get_user_model().objects.create_superuser(email="approver@example.com", password="x")
    other = get_user_model().objects.create_user(email="other@example.com", password="x")
    run = WorkflowRun.objects.create(
        workflow_key="gated",
        workflow_definition={"name": "gated", "steps": [{"type": "approval", "name": "gate"}]},
        user=approver,
        started_by=approver,
        status=WorkflowRun.Status.RUNNING,
        task_id="task-1",
    )
    StepRun.objects.create(
        run=run, sequence=0, step_name="gate", status="waiting", started_at=timezone.now()
    )

    assert [item["run_id"] for item in list_workflow_approvals(user=approver)] == [str(run.pk)]
    assert list_workflow_approvals(user=other) == []
