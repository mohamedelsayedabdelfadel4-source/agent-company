from transformers import pipeline
import json

# مجموعة بيانات وهمية لاختبار التوافق
dummy_data = [
    {"text": "مبروك الفرح يا عريس"},
    {"text": "دعوة جميلة جدًا"}
]

classifier = pipeline("sentiment-analysis", model="distilbert-base-uncased-finetuned-sst-غير معروف-english")
for item in dummy_data:
    print(classifier(item["text"]))
