import subprocess
import sys


def main():
    test = subprocess.run([sys.executable, '-B', '-m', 'unittest', '-v', 'test_store'], check=False)
    incident = subprocess.run([sys.executable, '-B', 'incident.py', '--case', 'all'], check=False)
    return incident.returncode or test.returncode


if __name__ == '__main__':
    sys.exit(main())
