from src.context import ContextMgr, ContextNode


def test_create_root():
    mgr = ContextMgr(system_prompt="You are helpful.")
    msgs = mgr.get_active_messages()
    assert len(msgs) == 1
    assert msgs[0]["role"] == "system"
    assert msgs[0]["content"] == "You are helpful."


def test_create_root_no_system():
    mgr = ContextMgr()
    msgs = mgr.get_active_messages()
    assert msgs == []


def test_append_message():
    mgr = ContextMgr()
    mgr.append_message("user", "hello")
    msgs = mgr.get_active_messages()
    assert len(msgs) == 1
    assert msgs[0]["role"] == "user"
    assert msgs[0]["content"] == "hello"


def test_append_tool_result():
    mgr = ContextMgr()
    mgr.append_tool_result("toolu_001", "result text")
    msgs = mgr.get_active_messages()
    assert len(msgs) == 1
    assert msgs[0]["role"] == "user"
    assert msgs[0]["content"] == [{"type": "tool_result", "tool_use_id": "toolu_001", "content": "result text"}]


def test_append_assistant_tool_use():
    mgr = ContextMgr()
    mgr.append_assistant_tool_use([
        {"type": "tool_use", "id": "toolu_001", "name": "search", "input": {"q": "x"}},
    ])
    msgs = mgr.get_active_messages()
    assert len(msgs) == 1
    assert msgs[0]["role"] == "assistant"
    assert len(msgs[0]["content"]) == 1
    assert msgs[0]["content"][0]["id"] == "toolu_001"


def test_fork_creates_child():
    mgr = ContextMgr(system_prompt="sys")
    mgr.append_message("user", "hi")
    original_id = mgr._active_id
    original_len = len(mgr.get_active_messages())

    mgr.fork("call_1")

    # Active node changed
    assert mgr._active_id != original_id
    # New active has same messages as parent
    active_msgs = mgr.get_active_messages()
    assert len(active_msgs) == original_len
    # Parent is now parked
    assert mgr._nodes[original_id].status == "parked"


def test_fork_and_merge_result():
    mgr = ContextMgr(system_prompt="sys")
    mgr.append_message("user", "analyze")

    mgr.fork("call_slow")
    mgr.append_message("assistant", "working on other things while waiting")

    # Parked result comes back
    mgr.merge_result("call_slow", "slow result is here")

    msgs = mgr.get_active_messages()
    # Should contain: system, user, assistant, tool_result
    assert len(msgs) == 4
    assert msgs[-1]["role"] == "user"
    assert msgs[-1]["content"][0]["tool_use_id"] == "call_slow"
    assert msgs[-1]["content"][0]["content"] == "slow result is here"


def test_get_active_messages_returns_copy():
    mgr = ContextMgr()
    mgr.append_message("user", "hi")
    msgs1 = mgr.get_active_messages()
    msgs2 = mgr.get_active_messages()
    msgs1.append({"role": "user", "content": "extra"})
    assert len(msgs2) == 1  # copy not affected
