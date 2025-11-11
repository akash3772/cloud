import subprocess
import sys

def install_package(package):
    subprocess.check_call([sys.executable, "-m", "pip", "install", package])

required_packages = [
    'python-dotenv',
    'requests'
]

print("Checking and installing required packages...")
for package in required_packages:
    try:
        __import__(package.replace('-', '_'))
        print(f"✓ {package} is already installed")
    except ImportError:
        print(f"Installing {package}...")
        install_package(package)
        print(f"✓ {package} has been installed")

print("\nAll required packages are installed!")
print("\nNow you can run your application with:")
print("python app.py")