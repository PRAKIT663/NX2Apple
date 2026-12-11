"""Compile and exercise the patched sizing block with synthetic profile data."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

runtime = Path(sys.argv[1])
source = (runtime / "src/kernel/xam/xam_user.cpp").read_text()
function = source.index("uint32_t XamUserReadProfileSettingsEx(")
size_read = source.index("  auto buffer_size =", function)
start = source.index("  const auto& user_profile", size_read)
end = source.index("  // Title ID", start)
template = Path(__file__).with_name("capacity.cpp.in").read_text()
with tempfile.TemporaryDirectory() as temp:
    test = Path(temp) / "check.cpp"
    exe = Path(temp) / "check"
    test.write_text(template.replace("// INSERT_PATCHED_SIZE_CALCULATION", source[start:end]))
    subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", str(test), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
print("Profile sizing checks passed.")
