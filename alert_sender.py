from twilio.rest import Client # pyright: ignore[reportMissingImports]
import os

# === START TWILIO CONFIGURATION ===
# IMPORTANT: Replace these placeholder values with your actual Twilio credentials.
# You can get these from your Twilio Console: https://www.twilio.com/console
ACCOUNT_SID = os.environ.get("TWILIO_ACCOUNT_SID", "ACf7c8fef6a50840a9c9583b07c6536cbd") # Your Account SID
AUTH_TOKEN = os.environ.get("TWILIO_AUTH_TOKEN", "c06e016848ac606bf5624488c498dd5e")                 # Your Auth Token

# This should be your Twilio phone number (for SMS) or your Twilio WhatsApp sender number
# For WhatsApp, it usually starts with 'whatsapp:+14155238886' for the sandbox
TWILIO_PHONE_NUMBER = os.environ.get("TWILIO_PHONE_NUMBER", "+12705185239") 
# === END TWILIO CONFIGURATION ===

# Initialize the Twilio client
# Check if credentials are still placeholders to avoid errors
if "ACxxxx" in ACCOUNT_SID or "your_auth_token" in AUTH_TOKEN:
    client = None
    print("WARNING: Twilio credentials are placeholders. SMS/WhatsApp alerts will be disabled.")
else:
    client = Client(ACCOUNT_SID, AUTH_TOKEN)

def send_alert_notification(recipient_phone, message, method='sms'):
    """
    Sends an alert message via Twilio SMS or WhatsApp.

    Args:
        recipient_phone (str): The recipient's phone number in E.164 format (e.g., +919999988888).
        message (str): The alert message to send.
        method (str): 'sms' or 'whatsapp'. Defaults to 'sms'.

    Returns:
        tuple: (bool, str) indicating success status and a confirmation/error message.
    """
    if client is None:
        return False, "Twilio client not initialized. Check credentials."

    try:
        # Prepend the correct prefix for WhatsApp if needed
        if method == 'whatsapp':
            from_number = f'whatsapp:{TWILIO_PHONE_NUMBER}'
            to_number = f'whatsapp:{recipient_phone}'
        else: # SMS
            from_number = TWILIO_PHONE_NUMBER
            to_number = recipient_phone

        # Send the message
        message_instance = client.messages.create(
            body=message,
            from_=from_number,
            to=to_number
        )
        print(f"Message sent successfully with SID: {message_instance.sid}")
        return True, f"Alert sent via {method.upper()} to {recipient_phone}"
    
    except Exception as e:
        # Handle common Twilio errors, like an unverified number on a trial account
        error_message = str(e)
        if "Permission to send an SMS has not been enabled" in error_message:
            return False, "SMS permissions not enabled for this region."
        if "is not a valid phone number" in error_message:
            return False, "Invalid recipient phone number format."
        if "Trial accounts cannot send messages to unverified numbers" in error_message:
             return False, "Twilio trial account cannot send to unverified numbers."
        
        print(f"Error sending message via Twilio: {e}")
        return False, f"Twilio Error: {e}"