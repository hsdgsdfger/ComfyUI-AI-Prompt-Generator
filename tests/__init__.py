"""测试包以隔离临时数据目录加载插件，避免污染真实用户数据。"""

import atexit
import importlib.util
import os
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
TEST_DATA_ROOT = Path(tempfile.mkdtemp(prefix="prompt_generator_tests_"))
os.environ["PROMPT_GENERATOR_DATA_DIR"] = str(TEST_DATA_ROOT)
PACKAGE_NAME = "prompt_generator_under_test"
spec = importlib.util.spec_from_file_location(PACKAGE_NAME, ROOT / "__init__.py", submodule_search_locations=[str(ROOT)])
plugin = importlib.util.module_from_spec(spec)
sys.modules[PACKAGE_NAME] = plugin
spec.loader.exec_module(plugin)
atexit.register(shutil.rmtree, TEST_DATA_ROOT, ignore_errors=True)
