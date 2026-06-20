# import os
# import json
# import base64
# from google import genai
# from google.genai import types
# from pyzbar.pyzbar import decode
# from PIL import Image


# # ⚠️ DO NOT hardcode API key in production
# GENAI_API_KEY = os.environ.get("GENAI_API_KEY")


# def generate_ocr_text(image_path, api_key):
#     """Extract text from image using Gemini."""
#     client = genai.Client(api_key=api_key)

#     with open(image_path, "rb") as f:
#         image_bytes = base64.b64encode(f.read()).decode("utf-8")

#     response = client.models.generate_content(
#         model="gemini-2.5-flash",
#         contents=[
#             "Extract the textual content from the following image and return only the plain transcription.",
#             types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"),
#         ],
#     )

#     return response.text.strip()


# def scan_qr(image_path):
#     """Extract QR code data from image."""
#     try:
#         img = Image.open(image_path)
#         decoded_objects = decode(img)

#         if not decoded_objects:
#             return []

#         qr_data_list = []
#         for obj in decoded_objects:
#             qr_text = obj.data.decode("utf-8")
#             try:
#                 qr_data_list.append(json.loads(qr_text))
#             except json.JSONDecodeError:
#                 qr_data_list.append(qr_text)

#         return qr_data_list

#     except Exception as e:
#         return [f"QR Scan Error: {e}"]


# def classify_document(image_path, api_key):
#     """Compare OCR text and QR data using Gemini."""
    
#     print("🔍 Extracting OCR text...")
#     ocr_text = generate_ocr_text(image_path, api_key)

#     print("📷 Scanning QR code...")
#     qr_results = scan_qr(image_path)

#     qr_serialized = json.dumps(qr_results, ensure_ascii=False, indent=2)

#     prompt = f"""
# You are given an Aadhaar card image's OCR transcription and the decoded QR payload.

# Determine whether the document appears ORIGINAL or FAKE.

# Respond ONLY in this JSON format:
# {{
#   "verdict": "Original|Fake",
#   "confidence": 0-100,
#   "reasoning": "brief explanation"
# }}

# OCR Transcription:
# {ocr_text}

# QR Data:
# {qr_serialized}
# """

#     client = genai.Client(api_key=api_key)

#     response = client.models.generate_content(
#         model="gemini-2.5-flash",
#         contents=[prompt]
#     )

#     return response.text.strip()


# if __name__ == "__main__":

#     if not GENAI_API_KEY:
#         raise RuntimeError("Set GENAI_API_KEY as environment variable.")

#     image_path = input("Enter Aadhaar card image path: ").strip()

#     if not os.path.exists(image_path):
#         print("Image path not found.")
#         exit(1)

#     try:
#         result = classify_document(image_path, GENAI_API_KEY)

#         print("\n==============================")
#         print("🧾 VERIFICATION RESULT")
#         print("==============================")
#         print(result)

#     except Exception as e:
#         print("Error:", e)


import os
import json
import base64
import re
from flask import Flask, request, jsonify
from flask_cors import CORS
from google import genai
from google.genai import types
from pyzbar.pyzbar import decode
from PIL import Image

# ==============================
# Flask Setup
# ==============================
app = Flask(__name__)
CORS(app)

GENAI_API_KEY = os.environ.get("GENAI_API_KEY")

if not GENAI_API_KEY:
    raise RuntimeError("Set GENAI_API_KEY as environment variable.")


# ==============================
# OCR USING GEMINI
# ==============================
def generate_ocr_text(image_path):
    client = genai.Client(api_key=GENAI_API_KEY)

    with open(image_path, "rb") as f:
        image_bytes = base64.b64encode(f.read()).decode("utf-8")

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=[
            "Extract all visible text from this Aadhaar card image. Return only plain text.",
            types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"),
        ],
        config=types.GenerateContentConfig(
            temperature=0.2
        )
    )

    return response.text.strip()


# ==============================
# QR SCAN
# ==============================
def scan_qr(image_path):
    try:
        img = Image.open(image_path)
        decoded_objects = decode(img)

        if not decoded_objects:
            return []

        qr_data_list = []
        for obj in decoded_objects:
            qr_text = obj.data.decode("utf-8", errors="ignore")
            qr_data_list.append(qr_text)

        return qr_data_list

    except Exception as e:
        print("QR ERROR:", e)
        return []


# ==============================
# Extract Aadhaar Number
# ==============================
def extract_aadhaar_number(text):
    match = re.search(r"\b\d{4}\s?\d{4}\s?\d{4}\b", text)
    if match:
        return match.group(0).replace(" ", "")
    return None


# ==============================
# CLASSIFICATION LOGIC
# ==============================
def classify_document(image_path):

    print("\n--- DEBUG START ---")

    # OCR
    ocr_text = generate_ocr_text(image_path)
    print("OCR TEXT:\n", ocr_text)

    ocr_aadhaar = extract_aadhaar_number(ocr_text)
    print("Extracted OCR Aadhaar:", ocr_aadhaar)

    # QR
    qr_results = scan_qr(image_path)
    print("QR Results:", qr_results)

    print("--- DEBUG END ---\n")

    # Basic validation first
    if not ocr_aadhaar:
        return {
            "verdict": "Fake",
            "confidence": 80,
            "reasoning": "Aadhaar number not clearly detected in OCR."
        }

    if not qr_results:
        return {
            "verdict": "Fake",
            "confidence": 75,
            "reasoning": "QR code not detected."
        }

    # AI comparison (safer prompt)
    prompt = f"""
You are verifying an Aadhaar card.

Rules:
1. Aadhaar number must be 12 digits.
2. QR code must be present.
3. Check if OCR text looks consistent and not manipulated.
4. Do NOT assume QR is JSON.
5. Only mark FAKE if strong inconsistency exists.

Respond ONLY in valid JSON:

{{
  "verdict": "Original|Fake",
  "confidence": number,
  "reasoning": "short explanation"
}}

OCR TEXT:
{ocr_text}

QR RAW DATA:
{qr_results}
"""

    client = genai.Client(api_key=GENAI_API_KEY)

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=[prompt],
        config=types.GenerateContentConfig(
            temperature=0.2
        )
    )

    raw_text = response.text.strip()

    # Remove markdown if model adds it
    if raw_text.startswith("```"):
        raw_text = raw_text.replace("```json", "").replace("```", "").strip()

    try:
        ai_result = json.loads(raw_text)
        return ai_result
    except:
        print("AI RAW RESPONSE:", raw_text)
        return {
            "verdict": "Original",
            "confidence": 60,
            "reasoning": "AI response format issue, assuming likely original."
        }


# ==============================
# API ROUTE
# ==============================
@app.route("/verify", methods=["POST"])
def verify():

    if "image" not in request.files:
        return jsonify({"error": "No image uploaded"}), 400

    file = request.files["image"]

    if file.filename == "":
        return jsonify({"error": "Empty filename"}), 400

    upload_path = "temp_upload.jpg"
    file.save(upload_path)

    try:
        result = classify_document(upload_path)

        status = "real" if result["verdict"].lower() == "original" else "fake"

        return jsonify({
            "status": status,
            "confidence": result.get("confidence"),
            "reasoning": result.get("reasoning")
        })

    except Exception as e:
        print("SERVER ERROR:", e)
        return jsonify({"error": str(e)}), 500

    finally:
        if os.path.exists(upload_path):
            os.remove(upload_path)


# ==============================
# RUN SERVER
# ==============================
if __name__ == "__main__":
    app.run(debug=True, port=5000)