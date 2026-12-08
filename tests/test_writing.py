from mingo.tools import writing


def test_a_summary_has_fewer_points_than_the_text_has_sentences():
    # 3 sentences became 5 points, one made up (seen on the real PC)
    asked = []

    class LLM:
        def chat(self, system, text, max_tokens=0):
            asked.append(system)
            return "- uno"

    writing.rewrite(LLM(), "La rivoluzione iniziò nel 1789. Il popolo aveva fame. Nacque la repubblica.", "riassumi")
    assert "massimo 2 punti" in asked[0] and "non aggiungere niente" in asked[0]
