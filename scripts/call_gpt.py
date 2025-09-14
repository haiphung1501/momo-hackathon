import base64
import requests

# OpenAI API Key
api_key = ""

# Function to encode the image
def encode_image(image_path):
  with open(image_path, "rb") as image_file:
    return base64.b64encode(image_file.read()).decode('utf-8')

# Path to your image
image_path = "./1.png"
image_path = "./2.png"
image_path = "./3.png"

# Getting the base64 string
base64_image_1 = encode_image(image_path)
base64_image_2 = encode_image(image_path)
base64_image_3 = encode_image(image_path)

headers = {
  "Content-Type": "application/json",
  "Authorization": f"Bearer {api_key}"
}

payload = {
  "model": "gpt-4o",
  "messages": [
    {
      "role": "system",
      "content": "You are a helpful senior mobile tester who is using an Android mobile application named Contacts.\nThe current task is: \"Create a new contact Stephen Bob, mobile number 12345678900\". Your goal is base on the history of the task execution, task end condition and the\ncurrent state of the app in image form to verify the task execution.",
    },
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "The current task is: \"Create a new contact Stephen Bob, mobile number 12345678900\"\nTask end condition: <1 sentence, start with \"The task is known to be completed when Jade Green successfully saves the new contact for Stephen Bob with the mobile number 12345678900.\">.\nI have ran 3 times to get 3 final screen, you have to check that which screen is suitable for the end condition of this tasks. You have to choose that base on the guide below.\n- The screen have to display full information about the tasks end condition.\n- The screen have to display the result of the tasks.\n- The screen is not relate should be excluded\n"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": f"data:image/jpeg;base64,{base64_image_1}"
          }
        },
        {
          "type": "text",
          "text": "This is the first screen, in the EditPageActivity, which is editing a contacts"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": f"data:image/jpeg;base64,{base64_image_2}"
          }
        },
        {
          "type": "text",
          "text": "This is the second screen, in the ViewContactActivity, which is information of contacts"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": f"data:image/jpeg;base64,{base64_image_3}"
          }
        },
        {
          "type": "text",
          "text": "This is the third screen, in the MainActivity, which is show contacts list"
        }
      ]
    },
    {
      "role": "assistant",
      "content": "===== Template =======\nYour response should be like this:\n1. Images that fit to the rule: <>\n2. Images that could be the final result: <>"
    }
  ],
  "max_tokens": 300
}

response = requests.post("https://api.openai.com/v1/chat/completions", headers=headers, json=payload)

print(response.json())
