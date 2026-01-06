import yaml

# todo 修改
CONFIG_PATH = "service/logic/config/agent_logic.yaml"

def load_config():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

