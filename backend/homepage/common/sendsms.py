# from config.settings import VASPRO_API
import logging
import os
import requests
import json

logger = logging.getLogger(__name__)

VASPRO_API  = os.environ.get('VASPRO_HOMEPAGE_API', '')



class sendSms:
    def __init__(self,phon_no,message):
        self.url = "https://sms.vaspro.co/v3/BulkSMS/api/create"
        self.phone_no =  phon_no
        self.message = message


    def send_sms(self):
        """Returns the provider's reply, or None if the SMS could not be sent. Never raises, so it cannot undo a booking or payment."""
        payload = json.dumps({
            "apiKey": VASPRO_API,
            "shortCode": "VasPro",
            "message": self.message,
            "recipient": str(self.phone_no),
            "callbackURL": "",
            "enqueue": 0
            })
        headers = {
            'Content-Type': 'application/json'
            }
        try:
            response = requests.request("POST", self.url, headers=headers, data=payload, timeout=10)
        except requests.RequestException as error:
            logger.warning("SMS not sent, VasPro could not be reached: %s", error)
            return None
        try:
            return response.json()
        except ValueError:
            logger.warning("SMS probably not sent, VasPro answered HTTP %s without JSON: %r", response.status_code, response.text[:200])
            return None



# sendSms("254713033508","hey").send_sms()
