from pathlib import Path

from dotenv import load_dotenv


def load_playground_env() -> Path:
    env_file = Path(__file__).resolve().parent.parent.parent / "playground" / ".env"

    if not env_file.exists():
        raise FileNotFoundError(env_file)

    load_dotenv(env_file)
    return env_file
