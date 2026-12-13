"""Six-step acceptance with real browser forms; reuse the unchanged artifact grader."""
import test_native_six_step as six

class NativeBrowserPipelineTests(six.NativeSixStepTests):
    browser = True
