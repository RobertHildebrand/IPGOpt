"""Local constrained method selection. Never execute text returned by a model."""

from http.client import HTTPConnection
import json


class OllamaAdvisor:
    """Use a locally installed Ollama model. No redirects, proxies, or downloads."""

    def __init__(self, model="llama3.1:8b", seed=17):
        self.model, self.seed = model, seed

    def __call__(self, context):
        actions = context["actions"]
        prompt = (
            "Select one IPG solver to maximize success within remaining wall time. "
            "brd: sequential responses, can cycle. core: fast restarted native "
            "responses. weighted-core: native potential descent. deletion: native "
            "proof of best equilibrium or absence for small player counts. "
            "exact: exhaustive proof for tiny games. bzr: MIP proof. "
            "For welfare, discovery is optional before proof. Choose only an offered "
            "name. State: " + json.dumps(context, sort_keys=True)
        )
        body = json.dumps(dict(
            model=self.model, prompt=prompt, stream=False,
            format={"type": "string", "enum": actions},
            options=dict(temperature=0, seed=self.seed, num_predict=16, num_ctx=2048),
        ))
        conn = HTTPConnection("127.0.0.1", 11434,
                              timeout=max(.001, .5 * context["remaining_seconds"]))
        try:
            conn.request("POST", "/api/generate", body, {"Content-Type":"application/json"})
            reply = conn.getresponse()
            if reply.status != 200:
                raise RuntimeError(f"Local Ollama returned HTTP {reply.status}")
            choice = json.loads(json.loads(reply.read(65536))["response"])
            if type(choice) is not str or choice not in actions:
                raise ValueError("Local model returned an unoffered action")
            return choice
        finally:
            conn.close()
