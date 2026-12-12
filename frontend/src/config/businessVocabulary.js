/**
 * Configuration du vocabulaire selon le type de commerce (pharmacy/shop)
 * Permet d'adapter l'interface pour les pharmacies et les boutiques
 */

// Vocabulaire par défaut (pharmacie)
const PHARMACY_VOCABULARY = {
  businessName: 'Pharmacie',
  businessNamePlural: 'Pharmacies',
  productLabel: 'Médicament',
  productLabelPlural: 'Médicaments',
  employeeRoles: {
    admin: 'Administrateur',
    pharmacien: 'Pharmacien',
    caissier: 'Caissier',
  },
  roleLabels: {
    admin: 'Administrateur',
    pharmacien: 'Pharmacien',
    caissier: 'Caissier',
  },
  appName: 'DynPharma',
  features: {
    prescriptions: true,
    insurance: true,
    expirationAlerts: true,
    onDuty: true,  // De garde
  },
};

// Vocabulaire pour les boutiques
const SHOP_VOCABULARY = {
  businessName: 'Boutique',
  businessNamePlural: 'Boutiques',
  productLabel: 'Article',
  productLabelPlural: 'Articles',
  employeeRoles: {
    admin: 'Gérant',
    pharmacien: 'Vendeur',  // Le rôle pharmacien devient Vendeur
    caissier: 'Caissier',
  },
  roleLabels: {
    admin: 'Gérant',
    pharmacien: 'Vendeur',
    caissier: 'Caissier',
  },
  appName: 'DynShop',
  features: {
    prescriptions: false,
    insurance: false,
    expirationAlerts: false,  // Optionnel pour les boutiques
    onDuty: false,
  },
};

/**
 * Retourne le vocabulaire adapté au type de commerce
 * @param {string} businessType - 'pharmacy' ou 'shop'
 * @returns {object} Vocabulaire correspondant
 */
export function getVocabulary(businessType) {
  return businessType === 'shop' ? SHOP_VOCABULARY : PHARMACY_VOCABULARY;
}

/**
 * Retourne le label du rôle selon le type de commerce
 * @param {string} role - 'admin', 'pharmacien', 'caissier'
 * @param {string} businessType - 'pharmacy' ou 'shop'
 * @returns {string}
 */
export function getRoleLabel(role, businessType) {
  const vocab = getVocabulary(businessType);
  return vocab.roleLabels[role] || role;
}

/**
 * Vérifie si une fonctionnalité est disponible pour le type de commerce
 * @param {string} feature - Nom de la fonctionnalité
 * @param {string} businessType - 'pharmacy' ou 'shop'
 * @returns {boolean}
 */
export function isFeatureEnabled(feature, businessType) {
  const vocab = getVocabulary(businessType);
  return vocab.features[feature] ?? true;
}

/**
 * Retourne le nom de l'application selon le type de commerce
 * @param {string} businessType - 'pharmacy' ou 'shop'
 * @returns {string}
 */
export function getAppName(businessType) {
  return businessType === 'shop' ? 'DynShop' : 'DynPharma';
}

export { PHARMACY_VOCABULARY, SHOP_VOCABULARY };
