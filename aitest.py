def search(query:str) -> str:
    print("query method")
    return "query method return"


if __name__ == '__main__':
    print(search("test"))


    response_text = """
    好的，我来写一个计算函数：
    
    ```python
    def add(a, b):
        return a + b
    
    result = add(1, 2)
    print(result)
    """
    parts = response_text.split("```")
    print(parts)
