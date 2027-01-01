from langchain_community.tools import DuckDuckGoSearchRun
search = DuckDuckGoSearchRun()
response = search.run("Vauly Wedding Invitations")
print(response)
