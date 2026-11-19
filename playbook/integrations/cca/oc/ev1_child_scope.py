#!/usr/bin/env python3
"""Per-child-task scoped dispatch and cold-start bootstrap for EV scenarios.

attempt11 forensics: S/A/B children shared ONE global label position -- the
spawned child's first conversation hit an already-exhausted position (instant
terminal, zero work) and the re-driven label then crashed constructing
package-dependent steps without FSM constants (provider 500 retry loop).
This mixin keys positions by the REAL task identity reconstructed
deterministically from the transcript (the private spawn prompt carries
task=<id>; main conversations carry no marker and keep plain label keys),
recreates the label's done event for every new (scope, label) so a previous
child's completion cannot green the next, and never greens a label from a
no-tool request (completed-session nudge): only actually-driven steps do."""
import time


class ChildScopeMixin:
    def _scope(self, request):
        """Task identity from this conversation's own spawn prompt, if any."""
        for message in request.get("messages", []):
            if message.get("role") != "user":
                continue
            content = message.get("content")
            if isinstance(content, list):
                content = "\n".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
            if isinstance(content, str) and " task=" in content:
                return content.rsplit(" task=", 1)[1].split()[0]
        return None

    def _scoped_const(self, request):
        """Latest VALID FSM constants receipt in THIS transcript, or None."""
        for result in reversed(self._json_results(request)):
            if isinstance(result, dict) and isinstance(result.get("const_vars"), dict) \
                    and result["const_vars"].get("session_id"):
                return result
        return None

    def _state(self, request):
        for result in reversed(self._json_results(request)):
            if isinstance(result, dict) and isinstance(result.get("const_vars"), dict) \
                    and result["const_vars"].get("session_id"):
                return result
        raise AssertionError("FSM state was not returned to the Mock provider")

    def __call__(self, request):
        if self.first_rejection is not None:
            # frozen marker: re-raising would drive a host 500-retry loop
            return "EV1-STOPPED-FIRST-ERROR"
        self._guard(request)
        label = self._label(request)
        if label:
            self._capture_child(label, request)
        if not request.get("tools"):
            # a completed/idle session nudge never greens the label
            return "CCA campaign" if label else "no scripted CCA action"
        if not label:
            return "no scripted CCA action"
        if str(label).startswith("CCA_ANALYSIS_CHILD") and self._json_results(request) \
                and self._scoped_const(request) is None:
            # degenerate constants (e.g. an empty const_vars): no dependent
            # steps can be constructed; a terminal marker, never a green
            return "CCA-CHILD-NO-FSM-STATE"
        scope = self._scope(request)
        key = (scope, label) if scope else label
        if key not in self.position:
            self.done[label] = type(self.done[label])()
        steps = self._steps(label, request)
        index = self.position.get(key, 0)
        if index >= len(steps):
            self.done[label].set()
            return "phase script complete"
        self.position[key] = index + 1
        action = steps[index]
        action = action() if callable(action) else action
        if action["tool"] == "fsm_fsm_try_transition":
            time.sleep(1)
        self.actions.append({"label": label, "index": index, "tool": action["tool"],
                             "arguments": action["arguments"]})
        return action
