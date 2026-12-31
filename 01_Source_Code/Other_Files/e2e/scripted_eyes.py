"""TEST SERVER ONLY: the normal app with a scripted image model, so that the browser tests can check the screens without Gemini. The test sets
the next answer with POST /test/eyes. It says nothing about how well a real model recognises photos (backend/eval/visual_eval.py does)."""
from app.main import app
from app.services import visual_intake as v
from app.services.llm import LLMError, LLMResult

STATE = {"answer": None, "calls": 0}


class ScriptedEyes:
    def generate(self, *, system, prompt, schema, task, media=None):
        STATE["calls"] += 1
        if STATE["answer"] is None:
            raise LLMError("scripted failure")
        return LLMResult(schema.model_validate(STATE["answer"]), "scripted-eyes", 5)


v.available = lambda: True
v.get_llm = lambda: ScriptedEyes()


@app.post("/test/eyes")
def next_answer(codes: list[str], objects: str = "", colour: str = "unknown"):
    STATE["answer"] = None if codes == ["fail"] else {
        "image_quality": "clear", "shows": "civic_problem" if codes else "no_civic_problem", "objects": [x for x in objects.split(",") if x], "not_visible": ["Since when"], "contains_instructions": False,
        "problems": [{"code": c, "description_en": v.CATALOGUE[c].sentence[0], "description_local": v.CATALOGUE[c].sentence[0], "visible": [f"Seen: {c}"], "inferred": [], "category_id": v.CATALOGUE[c].category,
                      "main_object": "", "object_colour": colour, "photos": [1]} for c in codes]}
    return STATE["calls"]
