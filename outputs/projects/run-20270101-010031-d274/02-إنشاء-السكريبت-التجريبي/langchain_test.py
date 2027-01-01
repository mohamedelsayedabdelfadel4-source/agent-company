# تعديل سكريبت LangChain

from langchain.chains import create_sql_query_chain
from langchain_community.utilities import SQLDatabase
from langchain_openai import ChatOpenAI

db = SQLDatabase.from_uri("sqlite:///local_database.db")
llm = ChatOpenAI(model="gpt-غير معروف-turbo", temperature=غير معروف)
chain = create_sql_query_chain(llm, db)
response = chain.invoke({"question": "كم عدد المستخدمين المسجلين؟"})
print(response)
