import tempfile
import unittest
from pathlib import Path

from scripts.ci.termux_am_gradle_retry_gate import is_retryable, main


class TermuxAmGradleRetryGateTest(unittest.TestCase):
    def test_explicit_429_is_retryable(self):
        self.assertTrue(is_retryable("Received status code 429 from server"))

    def test_forbidden_or_unauthorized_is_not_retryable(self):
        for code in (401, 403):
            self.assertFalse(is_retryable(f"Received status code {code} from server"))
            self.assertFalse(is_retryable(f"Received status code {code}\nReceived status code 429"))

    def test_single_missing_dependency_is_not_retryable(self):
        self.assertFalse(
            is_retryable(
                "Could not resolve all artifacts for configuration ':classpath'.\n"
                "Could not find example:actually-missing:9.9.9.\n"
                "https://dl.google.com/dl/android/maven2/\n"
                "https://repo.maven.apache.org/maven2/"
            )
        )

    def test_mass_known_coordinate_miss_is_retryable(self):
        missing = "\n".join(f"Could not find example:dep-{i}:1." for i in range(8))
        log = (
            "Could not resolve all artifacts for configuration ':classpath'.\n"
            "https://dl.google.com/dl/android/maven2/\n"
            "https://repo.maven.apache.org/maven2/\n"
            "org.jetbrains.kotlin:kotlin-stdlib-jdk8:1.9.20\n"
            "com.google.guava:guava:32.0.1-jre\n"
            + missing
        )
        self.assertTrue(is_retryable(log))

    def test_compile_failure_is_not_retryable(self):
        self.assertFalse(is_retryable("Execution failed for task ':app:compileReleaseJavaWithJavac'."))


if __name__ == "__main__":
    unittest.main()
