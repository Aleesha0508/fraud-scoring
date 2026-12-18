def explain_prediction(
    explainer,
    X,
    top_n: int = 3,
) -> list[str]:
    """
    Return the top positive SHAP contributors
    for a single transaction.
    """

    shap_values = explainer(X)

    # Extract SHAP values for the transaction.
    contributions = shap_values.values[0]

    # Pair feature names with their SHAP contributions.
    feature_contributions = list(
        zip(X.columns, contributions)
    )

    # Keep features that push the prediction towards fraud.
    positive_contributions = [
        (feature, value)
        for feature, value in feature_contributions
        if value > 0
    ]

    # Sort by contribution, highest first.
    positive_contributions.sort(
        key=lambda item: item[1],
        reverse=True,
    )

    # Select the top contributors.
    top_contributors = positive_contributions[:top_n]

    return [
        f"{feature} increased fraud risk (SHAP: {value:.4f})"
        for feature, value in top_contributors
    ]