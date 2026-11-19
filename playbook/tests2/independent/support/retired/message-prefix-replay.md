# Retired message-prefix replay helper

The prior helper treated every individual session-message prefix as a runtime replay request. Real duality now replays only complete provider capture requests and classifies partial tool-result event prefixes as waiting / `playbook_state`.
