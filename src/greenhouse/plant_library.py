"""Local plant catalogue and personal workspace storage."""

from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timezone
from pathlib import Path


CATALOGUE = [
    {
        "name": "Golden Pothos",
        "scientific_name": "Epipremnum aureum",
        "category": "Indoor foliage",
        "environment": "Indoor",
        "description": "A climbing foliage plant commonly grown in containers.",
        "care": "Provide suitable indirect light. Allow the growing medium to dry appropriately between watering.",
        "image_url": "https://commons.wikimedia.org/wiki/Special:FilePath/Epipremnum_aureum_(Golden_Pothos).jpg",
        "image_credit": "Slyronit, Wikimedia Commons, CC BY-SA 4.0.",
        "image_source": "https://commons.wikimedia.org/wiki/File:Epipremnum_aureum_(Golden_Pothos).jpg",
    },
    {
        "name": "Snake Plant",
        "scientific_name": "Dracaena trifasciata",
        "category": "Indoor foliage",
        "environment": "Indoor",
        "description": "An architectural foliage plant with upright, patterned leaves.",
        "care": "Use a well-draining growing medium. Avoid keeping the soil continuously wet.",
        "image_url": "https://commons.wikimedia.org/wiki/Special:FilePath/Snake_plant_(Sansevieria_trifasciata).jpg",
        "image_credit": "Krishnav25, Wikimedia Commons, CC0.",
        "image_source": "https://commons.wikimedia.org/wiki/File:Snake_plant_(Sansevieria_trifasciata).jpg",
    },
    {
        "name": "Spider Plant",
        "scientific_name": "Chlorophytum comosum",
        "category": "Indoor foliage",
        "environment": "Indoor",
        "description": "A foliage plant known for arching leaves and plantlets.",
        "care": "Provide bright indirect light and water according to growing-medium moisture.",
        "image_url": "",
        "image_credit": "",
        "image_source": "",
    },
    {
        "name": "Sweet Basil",
        "scientific_name": "Ocimum basilicum",
        "category": "Herb",
        "environment": "Indoor / Outdoor",
        "description": "An aromatic culinary herb grown for its leaves.",
        "care": "Provide ample light, warmth and consistent but well-drained moisture.",
        "image_url": "",
        "image_credit": "",
        "image_source": "",
    },
    {
        "name": "Tomato",
        "scientific_name": "Solanum lycopersicum",
        "category": "Vegetable",
        "environment": "Outdoor",
        "description": "A fruiting crop commonly grown in gardens and protected cultivation.",
        "care": "Provide strong sunlight, support where needed and consistent soil moisture.",
        "image_url": "",
        "image_credit": "",
        "image_source": "",
    },
    {
        "name": "Marigold",
        "scientific_name": "Tagetes",
        "category": "Flowering plant",
        "environment": "Outdoor",
        "description": "A flowering ornamental commonly grown in garden beds and containers.",
        "care": "Generally prefers sunny growing conditions and well-drained soil.",
        "image_url": "",
        "image_credit": "",
        "image_source": "",
    },
]


def _workspace_path(data_dir: Path) -> Path:
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "plant_workspace.json"


def load_workspace(data_dir: Path) -> dict:
    path = _workspace_path(data_dir)

    if not path.exists():
        workspace = {
            "profile": {
                "name": "",
                "greenhouse_name": "My Greenhouse",
                "location": "",
            },
            "plants": [],
            "observations": [],
            "active_sensor_plant_id": None,
            "sensor_assignment_history": [],
        }
        save_workspace(data_dir, workspace)
        return workspace

    try:
        with path.open("r", encoding="utf-8") as file:
            workspace = json.load(file)
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(
            "Could not read plant_workspace.json. "
            "Check the file before continuing."
        ) from exc

    if not isinstance(workspace, dict):
        raise RuntimeError("plant_workspace.json must contain a JSON object.")

        workspace.setdefault("profile", {})
    workspace.setdefault("plants", [])
    workspace.setdefault("observations", [])
    workspace.setdefault("active_sensor_plant_id", None)
    workspace.setdefault("sensor_assignment_history", [])

    return workspace


def save_workspace(data_dir: Path, workspace: dict) -> None:
    path = _workspace_path(data_dir)
    temporary_path = path.with_suffix(".tmp")

    with temporary_path.open("w", encoding="utf-8") as file:
        json.dump(workspace, file, indent=2, ensure_ascii=False)

    temporary_path.replace(path)


def add_catalogue_plant(
    workspace: dict,
    catalogue_plant: dict,
) -> None:
    plant = {
        **catalogue_plant,
        "id": str(uuid.uuid4()),
        "added_on": date.today().isoformat(),
        "custom": False,
        "personal_notes": "",
    }

    workspace["plants"].append(plant)


def add_custom_plant(
    workspace: dict,
    data_dir: Path,
    name: str,
    scientific_name: str,
    category: str,
    environment: str,
    care: str,
    notes: str,
    uploaded_image=None,
) -> None:
    clean_name = name.strip()

    if not clean_name:
        raise ValueError("Plant name cannot be empty.")

    image_path = ""

    if uploaded_image is not None:
        image_dir = data_dir / "plant_photos"
        image_dir.mkdir(parents=True, exist_ok=True)

        suffix = Path(uploaded_image.name).suffix.lower()

        if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
            raise ValueError("Use a JPG, PNG or WEBP image.")

        image_bytes = uploaded_image.getvalue()

        if len(image_bytes) > 5 * 1024 * 1024:
            raise ValueError("Plant photographs must be 5 MB or smaller.")

        filename = f"{uuid.uuid4().hex}{suffix}"
        destination = image_dir / filename
        destination.write_bytes(image_bytes)

        image_path = str(destination)

    plant = {
        "id": str(uuid.uuid4()),
        "name": clean_name,
        "scientific_name": scientific_name.strip(),
        "category": category,
        "environment": environment,
        "description": "Custom plant added to your collection.",
        "care": care.strip(),
        "image_url": "",
        "image_path": image_path,
        "image_credit": "User-provided photograph" if image_path else "",
        "image_source": "",
        "added_on": date.today().isoformat(),
        "custom": True,
        "personal_notes": notes.strip(),
    }

    workspace["plants"].append(plant)


def delete_plant(workspace: dict, plant_id: str) -> None:
    workspace["plants"] = [
        plant
        for plant in workspace["plants"]
        if plant.get("id") != plant_id
    ]

    workspace["observations"] = [
        item
        for item in workspace["observations"]
        if item.get("plant_id") != plant_id
    ]


def add_observation(
    workspace: dict,
    plant_id: str,
    observed_on: str,
    height_cm: float | None,
    leaf_count: int | None,
    notes: str,
) -> None:
    workspace["observations"].append({
        "id": str(uuid.uuid4()),
        "plant_id": plant_id,
        "observed_on": observed_on,
        "height_cm": height_cm,
        "leaf_count": leaf_count,
        "notes": notes.strip(),
    })
def set_active_sensor_plant(
    workspace: dict,
    plant_id: str | None,
    changed_at: datetime | None = None,
) -> bool:
    """Change the plant currently connected to the soil sensor.

    A history event is added only when the selected plant changes.
    """
    valid_ids = {
        plant.get("id")
        for plant in workspace.get("plants", [])
    }

    if plant_id is not None and plant_id not in valid_ids:
        raise ValueError("Selected plant does not exist in the workspace.")

    previous_id = workspace.get("active_sensor_plant_id")

    if previous_id == plant_id:
        return False

    timestamp = changed_at or datetime.now(timezone.utc)

    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("changed_at must be timezone-aware.")

    workspace.setdefault("sensor_assignment_history", [])
    workspace["sensor_assignment_history"].append(
        {
            "plant_id": plant_id,
            "changed_at": timestamp.astimezone(timezone.utc).isoformat(),
        }
    )

    workspace["active_sensor_plant_id"] = plant_id
    return True