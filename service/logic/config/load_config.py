import yaml

# todo 修改
CONFIG_PATH = "/home/wangyuhang/project/b2b_bw_agent_2026.1.5.14.00/service/logic/config/agent_logic.yaml"

def load_config():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

