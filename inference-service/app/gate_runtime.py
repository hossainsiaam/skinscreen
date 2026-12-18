"""
gate_runtime.py - photo checks shared by the notebook and the app server.

1. blur_crete(rgb): no-reference blur score (Crete-Roffet et al., 2007).
   0 = sharp, 1 = very blurry. It compares the photo with a re-blurred copy of
   itself: re-blurring a SHARP photo changes it a lot, re-blurring an already
   blurry photo changes it little. Unlike Laplacian variance it does not say
   "blurry" just because the skin is smooth, nor "sharp" because a lesion is rough.
   Measured at 256x256, i.e. at roughly the resolution the model actually sees.

2. SemanticGate: CLIP zero-shot check "is this ONE close-up photo of human skin?"
   It compares the photo with text descriptions (skin photo / collage /
   infographic / screenshot / inside of the mouth / eye / animal / object /
   drawing / blurry photo) and returns a probability per category.
"""
import numpy as np
import cv2


def blur_crete(rgb, size=256, k=9):
    gray = cv2.cvtColor(cv2.resize(np.asarray(rgb, dtype=np.uint8), (size, size),
                                   interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY).astype(np.float32)
    scores = []
    for axis, ksize in ((0, (1, k)), (1, (k, 1))):          # vertical, horizontal
        blurred = cv2.blur(gray, ksize)
        d_f = np.abs(np.diff(gray, axis=axis))
        d_b = np.abs(np.diff(blurred, axis=axis))
        s_f = d_f.sum()
        v = np.maximum(0.0, d_f - d_b).sum()
        scores.append((s_f - v) / (s_f + 1e-8))
    return float(max(scores))


SEMANTIC_PROMPTS = {
    "SKIN": ["a close-up photo of human skin",
             "a clinical photo of a skin rash",
             "a dermatology photo of a skin lesion",
             "a photo of red inflamed skin on a person's body",
             "a photo of healthy skin on an arm or a hand",
             "a photo of scaly skin plaques"],
    "COLLAGE": ["a collage of several different photos",
                "a grid of medical pictures with captions",
                "an infographic about skin diseases with text labels"],
    "TEXT": ["a screenshot of a document or a website", "a page of printed text", "a poster with words"],
    "MOUTH": ["a photo of the inside of a mouth", "a mouth ulcer on the gums or lips",
              "a photo of teeth, gums or a tongue"],
    "EYE": ["a close-up photo of an eye"],
    "NOT_HUMAN": ["a photo of an animal", "a photo of food", "a photo of an object",
                  "a photo of a room or furniture", "a photo of a landscape", "a photo of a plant or flower"],
    "DRAWING": ["a drawing, cartoon or illustration", "a 3D render or diagram"],
    "BLURRY": ["a very blurry, out-of-focus photo", "a photo with heavy motion blur"],
}

REASONS = {
    "COLLAGE": "it looks like several photos or an infographic in one image. Please upload ONE photo of ONE skin area",
    "TEXT": "it looks like a screenshot, document or text, not a photo of skin",
    "MOUTH": "it looks like the inside of the mouth (gums / lips / tongue). This app only checks skin",
    "EYE": "it looks like a close-up of an eye, not skin",
    "NOT_HUMAN": "it does not look like human skin (object, animal, food, room or scenery)",
    "DRAWING": "it looks like a drawing, illustration or diagram, not a real photo",
    "BLURRY": "it looks blurry or out of focus. Please retake a sharp photo",
}


class SemanticGate:
    def __init__(self, model_name="openai/clip-vit-base-patch32", device=None):
        import torch
        from transformers import CLIPModel, CLIPProcessor
        self.torch = torch
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.model = CLIPModel.from_pretrained(model_name).to(self.device).eval()
        self.proc = CLIPProcessor.from_pretrained(model_name)
        self.model_name = model_name
        self.cats, texts = [], []
        for c, ps in SEMANTIC_PROMPTS.items():
            self.cats += [c] * len(ps); texts += ps
        self.cats = np.array(self.cats)
        with torch.no_grad():
            t = self.proc(text=texts, return_tensors="pt", padding=True).to(self.device)
            e = self._text_embed(t)
            self.text = e / e.norm(dim=-1, keepdim=True)

    # get_text_features / get_image_features return a tensor in transformers 4.x but an
    # output OBJECT in 5.x -> call the encoders + projection layers directly (works in both)
    def _text_embed(self, t):
        out = self.model.text_model(input_ids=t["input_ids"], attention_mask=t.get("attention_mask"))
        return self.model.text_projection(out.pooler_output)

    def _image_embed(self, x):
        out = self.model.vision_model(pixel_values=x["pixel_values"])
        return self.model.visual_projection(out.pooler_output)

    def probs(self, rgbs, batch=32):
        """List of RGB uint8 arrays -> {category: (N,) probability}, categories sum to 1."""
        out = []
        for i in range(0, len(rgbs), batch):
            with self.torch.no_grad():
                x = self.proc(images=[np.asarray(r) for r in rgbs[i:i + batch]], return_tensors="pt").to(self.device)
                e = self._image_embed(x)
                e = e / e.norm(dim=-1, keepdim=True)
                p = (self.model.logit_scale.exp() * e @ self.text.T).softmax(dim=-1).cpu().numpy()
            out.append(p)
        p = np.concatenate(out)
        return {c: p[:, self.cats == c].sum(axis=1) for c in SEMANTIC_PROMPTS}

    @staticmethod
    def decide(probs, threshold, i=0):
        """-> (ok, category, message). ok=False when the skin probability is below threshold."""
        if probs["SKIN"][i] >= threshold:
            return True, "SKIN", ""
        cat = max((c for c in probs if c != "SKIN"), key=lambda c: probs[c][i])
        return False, cat, REASONS[cat]
