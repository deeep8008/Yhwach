def render_template(template: str, context: dict) -> str:
    out = template
    for k, v in context.items():
        out = out.replace(f"{{{{{k}}}}}", str(v))
    return out
