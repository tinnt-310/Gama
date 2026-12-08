import tempfile, unittest
from pathlib import Path
from unittest.mock import patch,Mock
from contextlib import ExitStack
from ranr.gama import controller as c

class TerminalProgress(unittest.TestCase):
    def verify_exit(self,exitcode):
        with tempfile.TemporaryDirectory() as td,ExitStack() as stack:
            stack.enter_context(patch.object(c,'ROOT',Path(td)))
            stack.enter_context(patch.object(c,'check'))
            stack.enter_context(patch.object(c,'owner_token',return_value={'pid':123}))
            stack.enter_context(patch.object(c,'durable_json'))
            final={'registered_jobs':20,'completed_jobs':20,'jobs':[]}
            progress=stack.enter_context(patch.object(c,'physical_progress',return_value=final))
            status=stack.enter_context(patch.object(c,'status'))
            child=Mock(pid=123,returncode=exitcode);child.poll.return_value=exitcode
            stack.enter_context(patch.object(c.subprocess,'Popen',return_value=child))
            if exitcode:
                with self.assertRaisesRegex(ValueError,'accuracy failed'):c.run_child('accuracy',['fixture'],{})
            else:c.run_child('accuracy',['fixture'],{})
            progress.assert_called_once()
            self.assertEqual(status.call_args.args,('accuracy',))
            self.assertEqual(status.call_args.kwargs['physical_accuracy_progress'],final)
            self.assertIsNone(status.call_args.kwargs['active_child_pid'])
            self.assertNotIn('passed',status.call_args.kwargs)
    def test_failed_gate_refreshes_completed_jobs_without_pass(self):self.verify_exit(1)
    def test_success_refreshes_completed_jobs(self):self.verify_exit(0)

if __name__=='__main__':unittest.main()
