"""
MEUTON Task Planner Tests
Run with: python tests/test_task_planner.py
"""

import sys
import os
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from core.task_planner import (
    TaskPlanner,
    StepResult,
    StepStatus,
    TaskPlan,
)
from core.brain import Brain
from core.actions import ActionEngine
from core.coding_agent import CodingAgent


def test_task_plan_init():
    """Test TaskPlan initialization."""
    plan = TaskPlan(
        task_description="Create a calculator",
        steps=["Create file: calculator.py", "Run the created file"],
        max_steps=10,
    )

    assert len(plan.steps) == 2
    assert len(plan.results) == 0
    assert plan.is_complete is False
    print("  ✅ TaskPlan initialization")


def test_task_plan_complete():
    """Test TaskPlan completeness check."""
    plan = TaskPlan(
        task_description="Test task",
        steps=["Step 1", "Step 2"],
    )

    plan.results = [
        StepResult("Step 1", StepStatus.SUCCESS, "Done"),
        StepResult("Step 2", StepStatus.SUCCESS, "Done"),
    ]

    assert plan.is_complete is True
    assert plan.all_succeeded is True
    print("  ✅ TaskPlan completeness")


def test_task_plan_partial_failure():
    """Test TaskPlan with partial failure."""
    plan = TaskPlan(
        task_description="Test task",
        steps=["Step 1", "Step 2"],
    )

    plan.results = [
        StepResult("Step 1", StepStatus.SUCCESS, "Done"),
        StepResult("Step 2", StepStatus.FAILURE, error="Failed"),
    ]

    assert plan.is_complete is True
    assert plan.all_succeeded is False
    print("  ✅ TaskPlan partial failure")


def test_task_planner_init():
    """Test TaskPlanner initialization."""
    brain = MagicMock()
    action_engine = ActionEngine()
    coding_agent = CodingAgent(workspace="workspace")

    planner = TaskPlanner(
        brain=brain,
        action_engine=action_engine,
        coding_agent=coding_agent,
        max_steps=10,
    )

    assert planner.max_steps == 10
    assert planner.max_retries == 1
    print("  ✅ TaskPlanner initialization")


def test_plan_task_coding():
    """Test planning a coding task."""
    brain = MagicMock()
    action_engine = ActionEngine()
    coding_agent = CodingAgent(workspace="workspace")
    planner = TaskPlanner(brain, action_engine, coding_agent)

    plan = planner.plan_task("Create a Python calculator and run it")

    assert len(plan.steps) >= 1
    assert any("create" in s.lower() for s in plan.steps)
    print("  ✅ Plan coding task")


def test_plan_task_action():
    """Test planning an action task."""
    brain = MagicMock()
    action_engine = ActionEngine()
    coding_agent = CodingAgent(workspace="workspace")
    planner = TaskPlanner(brain, action_engine, coding_agent)

    plan = planner.plan_task("Open Calculator")

    assert len(plan.steps) >= 1
    print("  ✅ Plan action task")


def test_plan_task_files():
    """Test planning a file listing task."""
    brain = MagicMock()
    action_engine = ActionEngine()
    coding_agent = CodingAgent(workspace="workspace")
    planner = TaskPlanner(brain, action_engine, coding_agent)

    plan = planner.plan_task("Show me the files in my project")

    assert any("list" in s.lower() or "file" in s.lower() for s in plan.steps)
    print("  ✅ Plan file listing task")


def test_plan_task_inspect():
    """Test planning an inspection task."""
    brain = MagicMock()
    action_engine = ActionEngine()
    coding_agent = CodingAgent(workspace="workspace")
    planner = TaskPlanner(brain, action_engine, coding_agent)

    plan = planner.plan_task("Inspect my Python files")

    assert any("inspect" in s.lower() for s in plan.steps)
    print("  ✅ Plan inspection task")


def test_execute_step_list_files():
    """Test executing a list files step."""
    brain = MagicMock()
    action_engine = ActionEngine()
    coding_agent = CodingAgent(workspace="workspace")
    planner = TaskPlanner(brain, action_engine, coding_agent)

    result = planner._list_files_step()

    assert result.step_name == "list_files"
    assert result.status == StepStatus.SUCCESS
    print("  ✅ Execute list files step")


def test_execute_step_action():
    """Test executing an action step."""
    brain = MagicMock()
    action_engine = ActionEngine()
    coding_agent = CodingAgent(workspace="workspace")
    planner = TaskPlanner(brain, action_engine, coding_agent)

    with patch.object(action_engine, "parse_command", return_value=None):
        result = planner._execute_action_step("Execute action: Open Calculator")
        assert result.status == StepStatus.FAILURE
        assert "No matching action" in result.error

    print("  ✅ Execute action step")


def test_execute_step_llm():
    """Test executing an LLM step."""
    brain = MagicMock()
    brain.chat.return_value = "I'm doing well, thank you!"
    action_engine = ActionEngine()
    coding_agent = CodingAgent(workspace="workspace")
    planner = TaskPlanner(brain, action_engine, coding_agent)

    result = planner._llm_step("Tell me a joke")

    assert result.step_name == "llm"
    assert result.status == StepStatus.SUCCESS
    print("  ✅ Execute LLM step")


def test_execute_step_llm_failure():
    """Test executing an LLM step with failure."""
    brain = MagicMock()
    brain.chat.side_effect = Exception("Connection failed")
    action_engine = ActionEngine()
    coding_agent = CodingAgent(workspace="workspace")
    planner = TaskPlanner(brain, action_engine, coding_agent)

    result = planner._llm_step("Tell me a joke")

    assert result.status == StepStatus.FAILURE
    print("  ✅ LLM failure handling")


def test_summarize_success():
    """Test summarizing a successful task."""
    planner = TaskPlanner(MagicMock(), ActionEngine(), CodingAgent(workspace="workspace"))

    plan = TaskPlan(
        task_description="Create a file",
        steps=["Create file: test.py", "Run the created file"],
    )
    plan.results = [
        StepResult("Create file: test.py", StepStatus.SUCCESS, "Created test.py"),
        StepResult("Run the created file", StepStatus.SUCCESS, "Output: Hello"),
    ]

    summary = planner.summarize(plan)
    assert "Task completed successfully" in summary
    print("  ✅ Summarize success")


def test_summarize_failure():
    """Test summarizing a failed task."""
    planner = TaskPlanner(MagicMock(), ActionEngine(), CodingAgent(workspace="workspace"))

    plan = TaskPlan(
        task_description="Create a file",
        steps=["Create file: test.py"],
    )
    plan.results = [
        StepResult("Create file: test.py", StepStatus.FAILURE, error="Disk full"),
    ]

    summary = planner.summarize(plan)
    assert "failed" in summary.lower()
    print("  ✅ Summarize failure")


def test_max_steps_limit():
    """Test that max_steps limit is respected."""
    planner = TaskPlanner(
        MagicMock(),
        ActionEngine(),
        CodingAgent(workspace="workspace"),
        max_steps=2,
    )

    plan = TaskPlan(
        task_description="Long task",
        steps=["Step 1", "Step 2", "Step 3", "Step 4", "Step 5"],
        max_steps=2,
    )

    assert plan.max_steps == 2
    assert len(plan.steps) == 5
    print("  ✅ Max steps limit")


def test_step_result_dataclass():
    """Test StepResult dataclass."""
    result = StepResult(
        step_name="test",
        status=StepStatus.SUCCESS,
        details="Done",
        error="",
    )

    assert result.step_name == "test"
    assert result.status == StepStatus.SUCCESS
    assert result.details == "Done"
    print("  ✅ StepResult dataclass")


def test_all_step_statuses():
    """Test all StepStatus enum values."""
    statuses = [StepStatus.PENDING, StepStatus.IN_PROGRESS, StepStatus.SUCCESS,
                StepStatus.FAILURE, StepStatus.SKIPPED]

    for status in statuses:
        result = StepResult("test", status)
        assert result.status == status

    print("  ✅ All StepStatus values")


def test_create_file_step():
    """Test creating a file step."""
    brain = MagicMock()
    brain.chat.return_value = "print('Hello, World!')"
    action_engine = ActionEngine()
    coding_agent = CodingAgent(workspace="workspace")
    planner = TaskPlanner(brain, action_engine, coding_agent)

    result = planner._create_file_step("test.py")

    assert result.step_name == "create_file"
    assert result.status == StepStatus.SUCCESS
    print("  ✅ Create file step")


def test_create_file_step_failure():
    """Test creating a file step when brain fails."""
    brain = MagicMock()
    brain.chat.side_effect = Exception("Model error")
    action_engine = ActionEngine()
    coding_agent = CodingAgent(workspace="workspace")
    planner = TaskPlanner(brain, action_engine, coding_agent)

    result = planner._create_file_step("test.py")

    assert result.status == StepStatus.FAILURE
    print("  ✅ Create file step failure")


def run_all_tests():
    print("=" * 60)
    print("MEUTON Task Planner Tests")
    print("=" * 60)

    test_task_plan_init()
    test_task_plan_complete()
    test_task_plan_partial_failure()
    test_task_planner_init()
    test_plan_task_coding()
    test_plan_task_action()
    test_plan_task_files()
    test_plan_task_inspect()
    test_execute_step_list_files()
    test_execute_step_action()
    test_execute_step_llm()
    test_execute_step_llm_failure()
    test_summarize_success()
    test_summarize_failure()
    test_max_steps_limit()
    test_step_result_dataclass()
    test_all_step_statuses()
    test_create_file_step()
    test_create_file_step_failure()

    print("\n" + "=" * 60)
    print("ALL TASK PLANNER TESTS PASSED!")
    print("=" * 60)


if __name__ == "__main__":
    run_all_tests()
