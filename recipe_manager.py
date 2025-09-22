"""
recipe_manager.py
Manages recipes (collections of node ids and values). Supports JSON persistence and Excel import/export.
"""

import json
from pathlib import Path
import logging
from typing import List, Dict, Any
import pandas as pd

logger = logging.getLogger(__name__)

class RecipeManager:
    def __init__(self, storage_dir: str = None):
        self.storage_dir = Path(storage_dir) if storage_dir else Path.cwd() / "recipes"
        self.storage_dir.mkdir(parents=True, exist_ok=True)

    def save_recipe(self, name: str, items: List[Dict[str, Any]]):
        """
        items: list of {"tag_name":str, "node_id":str, "value":Any, "data_type":str}
        """
        fn = self.storage_dir / f"{name}.json"
        with fn.open("w", encoding="utf-8") as f:
            json.dump(items, f, indent=2, default=str)
        logger.info("Saved recipe %s to %s", name, fn)
        return str(fn)

    def load_recipe(self, name: str):
        fn = self.storage_dir / f"{name}.json"
        if not fn.exists():
            raise FileNotFoundError(fn)
        with fn.open("r", encoding="utf-8") as f:
            items = json.load(f)
        return items

    def list_recipes(self):
        res = []
        for p in self.storage_dir.glob("*.json"):
            res.append(p.stem)
        return sorted(res)

    def delete_recipe(self, name: str):
        fn = self.storage_dir / f"{name}.json"
        if fn.exists():
            fn.unlink()
            return True
        return False

    def export_to_excel(self, name: str, target_path: str):
        items = self.load_recipe(name)
        df = pd.DataFrame(items)
        cols = ["tag_name", "node_id", "value", "data_type"]
        for c in cols:
            if c not in df.columns:
                df[c] = ""
        df = df[cols]
        df.to_excel(target_path, index=False)
        logger.info("Exported %s to %s", name, target_path)
        return target_path

    def import_from_excel(self, src_path: str):
        df = pd.read_excel(src_path)
        expected = ["tag_name", "node_id", "value"]
        if "node_id" not in df.columns:
            raise ValueError("Excel must contain 'node_id' column")
        items = []
        for _, row in df.iterrows():
            items.append({
                "tag_name": row.get("tag_name", "") if "tag_name" in df.columns else "",
                "node_id": str(row["node_id"]),
                "value": row.get("value", None) if "value" in df.columns else None,
                "data_type": row.get("data_type", "") if "data_type" in df.columns else ""
            })
        return items

if __name__ == "__main__":
    print("RecipeManager module loaded.")