from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class AgentLogger:
    entries: list[dict[str, Any]] = field(default_factory=list)

    def add(self, step: str, status: str, message: str, **metadata: Any) -> None:
        self.entries.append(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "step": step,
                "status": status,
                "message": message,
                "metadata": metadata,
            }
        )

    def write(self, output_dir: Path) -> None:
        output_dir.mkdir(parents=True, exist_ok=True)
        json_path = output_dir / "agent_logs.json"
        jsonl_path = output_dir / "agent_logs.jsonl"

        json_path.write_text(
            json.dumps(self.entries, ensure_ascii=True, indent=2),
            encoding="utf-8",
        )

        with jsonl_path.open("w", encoding="utf-8") as handle:
            for entry in self.entries:
                handle.write(json.dumps(entry, ensure_ascii=True) + "\n")

