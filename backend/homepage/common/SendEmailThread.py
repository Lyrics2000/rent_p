import logging
import threading

from django.core.mail import EmailMessage

logger = logging.getLogger(__name__)


class SendEmailThread(threading.Thread):
    """Sends one email in the background. A failure is logged and does not reach the visitor."""
    def __init__(self,email,message,subject):
        self.email = email
        self.message = message
        self.subject = subject
        threading.Thread.__init__(self)

    def run(self):
        # Nobody can receive mail at example.com. The demo data uses it.
        if self.email.lower().endswith('@example.com'):
            logger.info("Email not sent to a demo address: %s", self.subject)
            return
        try:
            EmailMessage(self.subject, self.message, to=[self.email]).send()
        except Exception as error:
            logger.warning("Email not sent (%s): %s", self.subject, error)
