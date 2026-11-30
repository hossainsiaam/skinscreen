Put the model files here. Unzip skin_disease_model_bundle.zip from Kaggle
(made by BLOCK 20 / BLOCK 14 of the notebook) into this folder:

    cnn_model.keras
    classifier_svm.pkl
    neutrosophic_transformer.pkl
    class_indices.pkl
    classes.pkl
    gate.pkl
    versions.json        (from BLOCK 20, the export cell)
    model_meta.json      (from BLOCK 20, the export cell)

best_cnn.keras, overall_metrics.csv and model_comparison.csv may also be in the
zip. The server ignores them.

For testing without a trained model:  python tools/make_standin_model.py --out models
