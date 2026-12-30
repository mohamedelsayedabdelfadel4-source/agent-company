from transformers import pipeline
generator = pipeline('text-generation', model='gptغير معروف')
result = generator('مرحباً بك في ڤاولي', max_length=غير معروف)
print(result)
