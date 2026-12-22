def build_prompt(question: str, schema: str, dialect: str, error_feedback: str = None) -> str:
    prompt = (
        "Return a single read-only SELECT statement for the requested database dialect. "
        "Do not include comments, markdown fences, or additional statements. "
        "Return JSON with keys sql, explanation, tables_used, complexity, and warnings.\n"
        f"Dialect: {dialect}\n"
        f"Schema:\n{schema or 'No schema supplied.'}\n"
        f"Question: {question}"
    )
    if error_feedback:
        prompt += f"\nCorrect the previous SQL using this feedback: {error_feedback}"
    return prompt
