import React, { useState, useEffect, useRef } from 'react';
import Layout from '../components/Layout';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { Label } from '../components/ui/label';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from '../components/ui/dialog';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../components/ui/select';
import { Plus, Search, ShoppingCart, X, Eye, CreditCard, Banknote, FileCheck, FileText, RotateCcw, History, Calendar, ScanLine, WifiOff, CloudOff, Loader2, Smartphone, Percent, DollarSign, CircleDollarSign, Wallet, CheckCircle, Pause, Timer, Tag, Zap, Printer, ShieldCheck } from 'lucide-react';
import { addItem, getDB } from '../services/indexedDB';
import { useOffline } from '../contexts/OfflineContext';
import api from '../services/api';
import { toast } from 'sonner';
import BarcodeScanner from '../components/BarcodeScanner';
import { createOfflineSale } from '../services/offlineService';
import { useQueryClient } from '@tanstack/react-query';
import { useSalesInfinite, useCreateSale } from '../hooks/useSales';
import { isServerUnreachable } from '../services/offlineQueue';
import { v4 as uuidv4 } from 'uuid';
import { useProducts } from '../hooks/useProducts';
import { useCustomers } from '../hooks/useCustomers';
import { useSettingsQuery } from '../hooks/useSettings';
import { useCreateReturn } from '../hooks/useReturns';
import { useOperationsHistoryInfinite } from '../hooks/useInfiniteScroll';
import { usePaymentMethods } from '../hooks/usePaymentMethods';
import { useCustomerAvailableCredit } from '../hooks/useDebts';
import { useCurrentShift, useCanOperate } from '../hooks/useShifts';
import { useShiftEligibility } from '../hooks/useShiftSchedules';
import { usePendingSales, usePendingSalesCount, useCreatePendingSale, useCancelPendingSale } from '../hooks/usePendingSales';
import { SkeletonSalesPage } from '../components/ui/skeleton-shimmer';
import { useAuth } from '../contexts/AuthContext';
import { ReceiptPromptDialog } from '../components/ReceiptPromptDialog';
import { CreditLimitAlert } from '../components/CreditLimitAlert';
import { printReceipt } from '../lib/receipt';
import { useConfirm } from '../components/ConfirmDialog';
import { searchProducts } from '../lib/productSearch';
import { useSellableLots } from '../hooks/useStockLots';
import { QuantityInput } from '../components/QuantityInput';
import { SaleInsuranceBlock, previewCoverage } from '../components/insurance/SaleInsuranceBlock';
import { LotHint } from '../components/sales/LotHint';
import { ProductDiscountForm } from '../components/sales/ProductDiscountForm';
import { PaymentDetailFields } from '../components/sales/PaymentDetailFields';
import { SaleDetailDialog } from '../components/sales/SaleDetailDialog';
import { ReturnDialog } from '../components/sales/ReturnDialog';
import { OperationsHistoryDialog } from '../components/sales/OperationsHistoryDialog';
import { ReturnDetailDialog } from '../components/sales/ReturnDetailDialog';
import { PendingSalesDialog } from '../components/sales/PendingSalesDialog';
import { openSaleInvoice } from '../lib/saleInvoice';
import { ResponsiveTable } from '@/components/ui/responsive-table';

const STAFF_DISCOUNT_MAX_RATE = 0.05; // pharmacien / vendeur / caissier : 5 % au plus (contrôlé aussi par le serveur)

const Sales = () => {
  const confirm = useConfirm();
  const { isOnline, refreshSyncStatus } = useOffline();
  const { user } = useAuth();
  const queryClient = useQueryClient();
  
  // État des filtres
  const [searchQuery, setSearchQuery] = useState('');
  const [searchDate, setSearchDate] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [salesViewFilter, setSalesViewFilter] = useState('all'); // 'all', 'completed', 'credit', 'partial', 'cancelled'
  
  // Ref pour l'intersection observer (infinite scroll)
  const loadMoreRef = useRef(null);
  
  // Debounce search query
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(searchQuery);
    }, 300);
    return () => clearTimeout(timer);
  }, [searchQuery]);
  
  // React Query hooks avec infinite scroll
  const { 
    data: salesData,
    isLoading: salesLoading, 
    isFetchingNextPage,
    hasNextPage,
    fetchNextPage,
    refetch: refetchSales 
  } = useSalesInfinite({
    limit: 20,
    search: debouncedSearch,
    dateFrom: searchDate,
    dateTo: searchDate,
    status: salesViewFilter === 'all' ? '' : salesViewFilter
  });
  
  // Aplatir les pages en une seule liste
  const sales = salesData?.pages?.flatMap(page => page.items) || [];
  const totalSales = salesData?.pages?.[0]?.total || 0;
  
  // Intersection Observer pour charger plus de données au scroll
  useEffect(() => {
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries[0].isIntersecting && hasNextPage && !isFetchingNextPage) {
          fetchNextPage();
        }
      },
      { threshold: 0.1 }
    );
    
    if (loadMoreRef.current) {
      observer.observe(loadMoreRef.current);
    }
    
    return () => observer.disconnect();
  }, [hasNextPage, isFetchingNextPage, fetchNextPage]);
  
  const { data: products = [], isLoading: productsLoading } = useProducts();
  const { data: customers = [], isLoading: customersLoading } = useCustomers();
  const { data: appSettings = { currency: 'GNF' } } = useSettingsQuery();
  
  // Historique des opérations avec infinite scroll
  const historyScrollRef = useRef(null);
  const { 
    data: operationsHistoryData,
    isLoading: historyLoading,
    isFetchingNextPage: historyFetchingNext,
    hasNextPage: historyHasNext,
    fetchNextPage: fetchNextHistoryPage,
    refetch: refetchHistory 
  } = useOperationsHistoryInfinite({
    limit: 20,
    type_filter: 'all'
  });
  
  const operationsHistory = operationsHistoryData?.pages?.flatMap(page => page.items) || [];
  const totalOperations = operationsHistoryData?.pages?.[0]?.total || 0;
  
  const { data: paymentMethods = [], isLoading: paymentMethodsLoading } = usePaymentMethods(true); // activeOnly=true
  
  // Ventes en attente
  const { data: pendingSales = [], isLoading: pendingSalesLoading, refetch: refetchPendingSales } = usePendingSales('pending');
  const { data: pendingSalesCount } = usePendingSalesCount();
  const createPendingSale = useCreatePendingSale();
  const cancelPendingSale = useCancelPendingSale();
  
  // Shift management - Les modales sont gérées globalement dans Layout.js
  const { data: currentShift } = useCurrentShift();
  // Vérifier si l'utilisateur peut effectuer des opérations (admin exempté)
  const { canOperate, reason: shiftBlockReason } = useCanOperate(user, currentShift);
  
  // Vérifier l'éligibilité de planification (pour restreindre l'accès hors horaires)
  const { data: shiftEligibility } = useShiftEligibility();
  const isAdmin = user?.role === 'admin';
  const isWithinScheduledHours = isAdmin || !!currentShift || shiftEligibility?.is_eligible;
  
  // Mutations
  const createSale = useCreateSale();
  const saleAttemptRef = useRef(null); // { content, id } : même panier renvoyé = même identifiant de vente
  const savingSaleRef = useRef(false);
  const createReturn = useCreateReturn();
  const { data: sellableLots = {} } = useSellableLots();

  // Local state
  const [showDialog, setShowDialog] = useState(false);
  const [receiptSale, setReceiptSale] = useState(null); // vente à proposer à l'impression
  const isDebtMethod = (m) => m === 'debt' || m === 'credit'; // « Crédit » = vente à crédit (dette)
  const [showDetailDialog, setShowDetailDialog] = useState(false);
  const [showReturnDialog, setShowReturnDialog] = useState(false);
  const [showHistoryDialog, setShowHistoryDialog] = useState(false);
  const [showReturnDetailDialog, setShowReturnDetailDialog] = useState(false);
  const [showPendingSalesDialog, setShowPendingSalesDialog] = useState(false);
  const [selectedSale, setSelectedSale] = useState(null);
  const [selectedReturnDetail, setSelectedReturnDetail] = useState(null);
  const [returnItems, setReturnItems] = useState([]);
  const [returnSplit, setReturnSplit] = useState(null); // répartition client / dette / assureur
  const [returnReason, setReturnReason] = useState('');
  const [historyFilter, setHistoryFilter] = useState('all'); // all, sales, returns
  const [saleReturns, setSaleReturns] = useState({});
  const [returnEligibility, setReturnEligibility] = useState(null);
  const [cart, setCart] = useState([]);
  const [selectedCustomer, setSelectedCustomer] = useState('');
  const [paymentMethod, setPaymentMethod] = useState('cash');
  const [discountType, setDiscountType] = useState('percent'); // 'percent' ou 'amount'
  const [discountValue, setDiscountValue] = useState('');
  // Détails de paiement selon le mode
  const [paymentDetails, setPaymentDetails] = useState({
    // Orange Money
    orange_sender_number: '',
    orange_ticket_ref: '',
    // MTN Money
    mtn_sender_number: '',
    mtn_ticket_ref: '',
    // Chèque
    check_holder_name: '',
    check_number: '',
    check_bank: '',
    // Carte bancaire
    card_holder_name: '',
    card_last_digits: '',
    card_bank: '',
  });
  const [productSearch, setProductSearch] = useState('');
  const [customerSearch, setCustomerSearch] = useState('');
  const [showCustomerDropdown, setShowCustomerDropdown] = useState(false);
  const [showBarcodeScanner, setShowBarcodeScanner] = useState(false);
  
  // États pour le paiement mixte (2 modes de paiement)
  const [useMixedPayment, setUseMixedPayment] = useState(false);
  const [secondPaymentMethod, setSecondPaymentMethod] = useState('');
  const [firstPaymentAmount, setFirstPaymentAmount] = useState('');
  const [secondPaymentAmount, setSecondPaymentAmount] = useState('');
  const [secondPaymentDetails, setSecondPaymentDetails] = useState({
    orange_sender_number: '',
    orange_ticket_ref: '',
    mtn_sender_number: '',
    mtn_ticket_ref: '',
    check_holder_name: '',
    check_number: '',
    check_bank: '',
    card_holder_name: '',
    card_last_digits: '',
    card_bank: '',
  });
  
  // États pour la dette (en plus du paiement mixte)
  const [useDebtPayment, setUseDebtPayment] = useState(false);
  const [saleInsurance, setSaleInsurance] = useState({ enabled: false, dependent_id: '', rate: '', member: null });
  const [debtAmount, setDebtAmount] = useState('');

  const EMPTY_PAYMENT_DETAILS = {
    orange_sender_number: '', orange_ticket_ref: '', mtn_sender_number: '', mtn_ticket_ref: '',
    check_holder_name: '', check_number: '', check_bank: '', card_holder_name: '', card_last_digits: '', card_bank: '',
  };

  // Remet le formulaire « Nouvelle vente » à zéro (appelé à chaque fermeture du dialogue)
  const resetSaleForm = () => {
    setCart([]);
    setSelectedCustomer('');
    setCustomerSearch('');
    setShowCustomerDropdown(false);
    setProductSearch('');
    setPaymentMethod('cash');
    setPaymentDetails({ ...EMPTY_PAYMENT_DETAILS });
    setDiscountType('percent');
    setDiscountValue('');
    setUseMixedPayment(false);
    setSecondPaymentMethod('');
    setFirstPaymentAmount('');
    setSecondPaymentAmount('');
    setSecondPaymentDetails({ ...EMPTY_PAYMENT_DETAILS });
    setUseDebtPayment(false);
    setDebtAmount('');
    setPromoCode(''); setPromoCodeValidation(null); setPromoCodeError('');
    setAutomaticDiscounts([]);
    setShowProductDiscount(null);
  };

  const handleSaleDialogChange = (open) => {
    setShowDialog(open);
    if (!open) resetSaleForm();
  };
  
  // États pour le code promo
  const [promoCode, setPromoCode] = useState('');
  const [promoCodeValidation, setPromoCodeValidation] = useState(null); // {valid, discount_amount, ...}
  const [promoCodeLoading, setPromoCodeLoading] = useState(false);
  const [promoCodeError, setPromoCodeError] = useState('');
  
  // États pour les rabais automatiques
  const [automaticDiscounts, setAutomaticDiscounts] = useState([]);
  const [automaticDiscountsLoading, setAutomaticDiscountsLoading] = useState(false);
  const [showProductDiscount, setShowProductDiscount] = useState(null); // index du produit à modifier
  
  // Vérifie si le mode de paiement actuel est Mobile Money
  const isMobileMoneyPayment = paymentMethod === 'orange_money' || paymentMethod === 'mtn_money';
  const isSecondMobileMoneyPayment = secondPaymentMethod === 'orange_money' || secondPaymentMethod === 'mtn_money';
  
  // Obtenir le téléphone du client sélectionné (pour le champ N° Expéditeur)
  const getSelectedCustomerPhone = () => {
    if (selectedCustomer && selectedCustomer !== 'none') {
      const customer = customers.find(c => c.id === selectedCustomer);
      if (customer?.phone) {
        return customer.phone;
      }
    }
    return '';
  };
  
  
  // Hook pour vérifier le crédit disponible du client sélectionné
  const { data: customerCredit, isLoading: creditLoading } = useCustomerAvailableCredit(selectedCustomer);

  // Fonction pour formater avec la devise chargée
  const formatAmount = (amount) => {
    const currency = appSettings?.currency || 'EUR';
    const symbols = { USD: '$', CAD: '$ CAD', EUR: '€', XOF: 'FCFA', GNF: 'GNF' };
    const decimals = { USD: 2, CAD: 2, EUR: 2, XOF: 0, GNF: 0 };
    const dec = decimals[currency] ?? 2;
    const formatted = (amount || 0).toLocaleString('fr-FR', { minimumFractionDigits: dec, maximumFractionDigits: dec });
    return `${formatted} ${symbols[currency] || currency}`;
  };

  const refreshData = async () => {
    try {
      if ('caches' in window) {
        const cacheNames = await caches.keys();
        await Promise.all(cacheNames.map(name => caches.delete(name)));
      }
      
      try {
        const db = await getDB();
        await db.clear('sales');
      } catch (error) {
        console.warn('Could not clear IndexedDB:', error);
      }
      
      await Promise.all([
        refetchSales(),
        refetchHistory(),
        queryClient.invalidateQueries({ queryKey: ['products'] }),
      ]);
    } catch (error) {
      console.error('Error refreshing data:', error);
    }
  };

  // Quantité vendable : stock moins les périmés (le serveur refait ce contrôle à la vente)
  const sellableStock = (product) => Math.min(product.stock, sellableLots[product.id]?.sellable ?? product.stock);

  const addToCart = (product) => {
    const available = sellableStock(product);
    if (product.is_active === false) {
      toast.error(`${product.name} est désactivé : il ne peut plus être vendu`);
      return;
    }
    if (product.stock > 0 && available <= 0) {
      toast.error(`${product.name} : tout le stock est périmé`, { description: 'Déclarez-le dans Pertes pour le sortir du stock.' });
      return;
    }
    if (product.stock <= 0) {
      toast.error(`${appSettings?.business_type === 'shop' ? 'Article' : 'Produit'} en rupture de stock`);
      return;
    }
    
    const existing = cart.find((item) => item.product_id === product.id);
    if (existing) {
      // Vérifier si le produit se vend au poids (quantités décimales)
      const increment = product.sold_by_weight ? 0.5 : 1;
      if (existing.quantity + increment > available) {
        toast.error('Stock insuffisant');
        return;
      }
      setCart(
        cart.map((item) =>
          item.product_id === product.id
            ? { ...item, quantity: Math.round((item.quantity + increment) * 1000) / 1000 }
            : item
        )
      );
    } else {
      // Premier ajout : quantité initiale selon le type de produit
      const initialQty = product.sold_by_weight ? Math.min(1, available) : 1;
      setCart([...cart, { 
        product_id: product.id, 
        name: product.name, 
        price: product.price, 
        quantity: initialQty, 
        max_stock: available,
        sold_by_weight: product.sold_by_weight || false,
        unit_abbr: product.unit_abbr || (product.sold_by_weight ? 'kg' : 'unité')
      }]);
    }
    toast.success(`${product.name} ajouté au panier`);
    setProductSearch(''); // Vider le champ de recherche après ajout
  };

  const removeFromCart = (productId) => {
    setCart(cart.filter((item) => item.product_id !== productId));
  };

  const updateQuantity = (productId, qty) => {
    const item = cart.find(i => i.product_id === productId);
    if (item && qty > item.max_stock) {
      toast.error('Stock insuffisant');
      return;
    }
    setCart(
      cart.map((item) =>
        item.product_id === productId ? { ...item, quantity: qty } : item
      )
    );
  };

  // Appliquer un rabais sur un produit individuel
  const applyProductDiscount = (productId, type, value, reason = '') => {
    const target = cart.find((item) => item.product_id === productId);
    if (!isAdmin && target) {
      const lineTotal = target.price * target.quantity;
      const asked = type === 'percent' ? (lineTotal * (parseFloat(value) || 0)) / 100 : (parseFloat(value) || 0);
      if (asked > lineTotal * STAFF_DISCOUNT_MAX_RATE + 1) {
        toast.error('Remise limitée à 5 % du prix de vente');
        return;
      }
    }
    setCart(
      cart.map((item) => {
        if (item.product_id === productId) {
          const subtotal = item.price * item.quantity;
          let discountAmount = 0;
          if (type === 'percent') {
            // Calcul précis du pourcentage avec arrondi correct
            discountAmount = Math.round((subtotal * (parseFloat(value) || 0)) / 100 * 100) / 100;
          } else {
            discountAmount = Math.min(parseFloat(value) || 0, subtotal);
          }
          // Arrondir au GNF entier pour éviter les décimales
          discountAmount = Math.round(discountAmount);
          return {
            ...item,
            discount_type: type,
            discount_value: parseFloat(value) || 0,
            discount_amount: discountAmount,
            discount_reason: reason,
            final_subtotal: subtotal - discountAmount
          };
        }
        return item;
      })
    );
    setShowProductDiscount(null);
    toast.success('Rabais appliqué');
  };

  // Supprimer le rabais d'un produit
  const removeProductDiscount = (productId) => {
    setCart(
      cart.map((item) => {
        if (item.product_id === productId) {
          const { discount_type, discount_value, discount_amount, discount_reason, final_subtotal, ...rest } = item;
          return rest;
        }
        return item;
      })
    );
  };

  // Valider un code promo
  const validatePromoCode = async () => {
    if (!promoCode.trim()) {
      toast.error('Veuillez saisir un code promo');
      return;
    }

    setPromoCodeLoading(true);
    setPromoCodeError('');
    
    try {
      const response = await api.post('/discounts/promo-codes/validate', {
        code: promoCode.trim(),
        cart_subtotal: calculateSubtotal(),
        customer_id: selectedCustomer && selectedCustomer !== 'none' ? selectedCustomer : null,
        cart_items: cart.map(item => ({
          product_id: item.product_id,
          quantity: item.quantity,
          subtotal: item.price * item.quantity
        }))
      });
      
      setPromoCodeValidation(response.data);
      toast.success(`Code promo valide ! Réduction: ${formatAmount(response.data.discount_amount)}`);
    } catch (error) {
      const message = error.response?.data?.detail || 'Code promo invalide';
      setPromoCodeError(message);
      setPromoCodeValidation(null);
      toast.error(message);
    } finally {
      setPromoCodeLoading(false);
    }
  };

  // Supprimer le code promo
  const removePromoCode = () => {
    setPromoCode('');
    setPromoCodeValidation(null);
    setPromoCodeError('');
  };

  // Calculer le sous-total avant rabais (inclut les rabais produit)
  const calculateSubtotal = () => {
    return cart.reduce((sum, item) => sum + item.price * item.quantity, 0);
  };

  // Calculer les rabais automatiques
  const calculateAutomaticDiscounts = async () => {
    if (cart.length === 0) {
      setAutomaticDiscounts([]);
      return;
    }

    setAutomaticDiscountsLoading(true);
    try {
      const subtotal = cart.reduce((sum, item) => sum + item.price * item.quantity, 0);
      const response = await api.post('/discounts/calculate', {
        cart_subtotal: subtotal,
        customer_id: selectedCustomer && selectedCustomer !== 'none' ? selectedCustomer : null,
        cart_items: cart.map(item => ({
          product_id: item.product_id,
          quantity: item.quantity,
          subtotal: item.price * item.quantity,
          category_id: item.category_id || null,
          expiry_date: item.expiry_date || null
        })),
        promo_code: null // On ne passe pas le code ici, il est géré séparément
      });
      
      const discounts = response.data.automatic_discounts || [];
      setAutomaticDiscounts(discounts);
      
      // Notifier si de nouveaux rabais ont été appliqués
      if (discounts.length > 0 && automaticDiscounts.length === 0) {
        toast.info(`${discounts.length} rabais automatique(s) appliqué(s)!`, { duration: 3000 });
      }
    } catch (error) {
      console.error('Error calculating automatic discounts:', error);
      // Ne pas effacer les rabais existants en cas d'erreur réseau
    } finally {
      setAutomaticDiscountsLoading(false);
    }
  };

  // Recalculer les rabais automatiques quand le panier ou le client change
  useEffect(() => {
    const timer = setTimeout(() => {
      calculateAutomaticDiscounts();
    }, 500); // Debounce de 500ms pour éviter trop d'appels
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cart.length, selectedCustomer, JSON.stringify(cart.map(i => ({ id: i.product_id, qty: i.quantity })))]);

  // Calculer le sous-total avant rabais (déjà défini ci-dessus, supprimé le doublon)

  // Calculer le total des rabais produit
  const calculateProductDiscounts = () => {
    return cart.reduce((sum, item) => sum + (item.discount_amount || 0), 0);
  };

  // Calculer le total des rabais automatiques
  const calculateAutomaticDiscountAmount = () => {
    return automaticDiscounts.reduce((sum, d) => sum + (d.discount_amount || 0), 0);
  };

  // Calculer le montant du rabais manuel (existant)
  const calculateManualDiscountAmount = () => {
    const subtotal = calculateSubtotal() - calculateProductDiscounts() - calculateAutomaticDiscountAmount();
    const value = parseFloat(discountValue) || 0;
    if (discountType === 'percent') {
      // Calcul précis du pourcentage avec arrondi correct
      const discountAmount = (subtotal * value) / 100;
      return Math.round(discountAmount * 100) / 100; // Arrondir à 2 décimales puis au GNF entier
    }
    return Math.min(value, subtotal);
  };

  // Calculer le montant total des rabais (tous types confondus)
  const calculateDiscountAmount = () => {
    const productDiscounts = calculateProductDiscounts();
    const autoDiscounts = calculateAutomaticDiscountAmount();
    const promoDiscount = promoCodeValidation?.discount_amount || 0;
    const manualDiscount = calculateManualDiscountAmount();
    
    return productDiscounts + autoDiscounts + promoDiscount + manualDiscount;
  };

  // Calculer le total après rabais
  const calculateTotal = () => {
    return Math.max(0, calculateSubtotal() - calculateDiscountAmount());
  };

  // Montant dû par le client : la part assurance n'est ni payée par lui, ni mise à crédit
  const insuredSale = saleInsurance.enabled && saleInsurance.member && selectedCustomer && selectedCustomer !== 'none';
  const clientDue = insuredSale
    ? previewCoverage(saleInsurance.member, saleInsurance.rate, cart, products, calculateTotal()).patient
    : calculateTotal();
  const requestedDebt = isDebtMethod(paymentMethod) ? clientDue
    : useMixedPayment && isDebtMethod(secondPaymentMethod) ? (parseFloat(secondPaymentAmount) || 0)
    : useDebtPayment ? Math.min(parseFloat(debtAmount) || 0, clientDue) : 0;

  // Valider les détails de paiement - DYNAMIQUE avec validations avancées
  const validatePaymentDetails = () => {
    const selectedMethod = paymentMethods.find(m => m.code === paymentMethod);
    
    // Si pas de méthode sélectionnée ou pas de champs requis, valide
    if (!selectedMethod || !selectedMethod.required_fields || selectedMethod.required_fields.length === 0) {
      return true;
    }
    
    // Vérifier chaque champ requis
    for (const field of selectedMethod.required_fields) {
      if (field.required) {
        const fieldKey = `${paymentMethod}_${field.name}`;
        const value = paymentDetails[fieldKey] || '';
        const trimmedValue = typeof value === 'string' ? value.trim() : value;
        
        // Vérification champ vide
        if (!trimmedValue) {
          toast.error(`Veuillez saisir: ${field.label}`);
          return false;
        }
        
        // Validation longueur minimale
        if (field.minLength && trimmedValue.length < field.minLength) {
          toast.error(`${field.label} doit contenir au moins ${field.minLength} caractères`);
          return false;
        }
        
        // Validation longueur exacte (ex: 4 derniers chiffres carte)
        if (field.maxLength && field.name === 'last_digits' && trimmedValue.length !== field.maxLength) {
          toast.error(`${field.label} doit contenir exactement ${field.maxLength} chiffres`);
          return false;
        }
        
        // Validation numéro de téléphone (type tel)
        if (field.type === 'tel') {
          const phoneRegex = /^[0-9\s\-+()]+$/;
          if (!phoneRegex.test(trimmedValue)) {
            toast.error(`${field.label}: format de numéro invalide`);
            return false;
          }
          // Vérifier longueur min pour téléphone
          const digitsOnly = trimmedValue.replace(/\D/g, '');
          if (digitsOnly.length < 8) {
            toast.error(`${field.label}: numéro trop court (minimum 8 chiffres)`);
            return false;
          }
        }
        
        // Validation référence marchand (format alphanumérique avec points)
        if (field.name === 'ticket_ref') {
          const refRegex = /^[A-Za-z0-9.\-_]+$/;
          if (!refRegex.test(trimmedValue)) {
            toast.error(`${field.label}: format invalide (lettres, chiffres et points uniquement)`);
            return false;
          }
        }
        
        // Validation numéro de chèque (chiffres uniquement)
        if (field.name === 'check_number') {
          const checkRegex = /^[0-9]+$/;
          if (!checkRegex.test(trimmedValue)) {
            toast.error(`${field.label}: doit contenir uniquement des chiffres`);
            return false;
          }
        }
        
        // Validation 4 derniers chiffres carte (chiffres uniquement)
        if (field.name === 'last_digits') {
          const digitsRegex = /^[0-9]+$/;
          if (!digitsRegex.test(trimmedValue)) {
            toast.error(`${field.label}: doit contenir uniquement des chiffres`);
            return false;
          }
        }
      }
    }
    
    return true;
  };

  // Réinitialiser les détails de paiement
  const resetPaymentDetails = () => {
    setPaymentDetails({
      orange_sender_number: '',
      orange_ticket_ref: '',
      mtn_sender_number: '',
      mtn_ticket_ref: '',
      check_holder_name: '',
      check_number: '',
      check_bank: '',
      card_holder_name: '',
      card_last_digits: '',
      card_bank: '',
    });
    setSecondPaymentDetails({
      orange_sender_number: '',
      orange_ticket_ref: '',
      mtn_sender_number: '',
      mtn_ticket_ref: '',
      check_holder_name: '',
      check_number: '',
      check_bank: '',
      card_holder_name: '',
      card_last_digits: '',
      card_bank: '',
    });
  };

  // Réinitialiser le paiement mixte
  const resetMixedPayment = () => {
    setUseMixedPayment(false);
    setSecondPaymentMethod('');
    setFirstPaymentAmount('');
    setSecondPaymentAmount('');
    resetPaymentDetails();
  };

  // Effet pour pré-remplir le numéro de téléphone du client pour Mobile Money
  React.useEffect(() => {
    if (isMobileMoneyPayment) {
      // Pré-remplir uniquement avec le numéro du client sélectionné
      const customerPhone = getSelectedCustomerPhone();
      const fieldKey = `${paymentMethod}_sender_number`;
      setPaymentDetails(prev => ({
        ...prev,
        [fieldKey]: customerPhone // Vide si pas de client ou client sans téléphone
      }));
    }
  }, [paymentMethod, selectedCustomer]);

  // Effet pour pré-remplir le numéro de téléphone pour le second mode de paiement (Mobile Money)
  React.useEffect(() => {
    if (isSecondMobileMoneyPayment && useMixedPayment) {
      // Pré-remplir avec le numéro du client sélectionné
      const customerPhone = getSelectedCustomerPhone();
      const fieldKey = `${secondPaymentMethod}_sender_number`;
      setSecondPaymentDetails(prev => ({
        ...prev,
        [fieldKey]: customerPhone
      }));
    }
  }, [secondPaymentMethod, selectedCustomer, useMixedPayment]);

  // Effet pour calculer automatiquement le second montant en paiement mixte
  React.useEffect(() => {
    if (useMixedPayment) {
      const total = calculateTotal();
      const first = parseFloat(firstPaymentAmount) || 0;
      const remaining = Math.max(0, Math.round((total - first) * 100) / 100);
      setSecondPaymentAmount(remaining.toString());
    }
  }, [firstPaymentAmount, useMixedPayment, cart, discountValue, discountType]);

  // ============================================
  // GESTION DES VENTES EN ATTENTE
  // ============================================
  
  // Mettre une vente en attente
  const handlePutOnHold = async () => {
    if (cart.length === 0) {
      toast.error('Le panier est vide');
      return;
    }
    
    const subtotal = cart.reduce((sum, item) => sum + (item.price * item.quantity), 0);
    const discountAmount = calculateDiscountAmount();
    const total = subtotal - discountAmount;
    
    const pendingSaleData = {
      customer_id: selectedCustomer && selectedCustomer !== 'none' ? selectedCustomer : null,
      items: cart.map(item => ({
        product_id: item.product_id,
        product_name: item.name,
        quantity: Number(item.quantity) || 1,
        unit_price: Number(item.price) || 0,
      })),
      subtotal: Number(subtotal) || 0,
      discount_type: discountValue && !isNaN(parseFloat(discountValue)) && parseFloat(discountValue) > 0 ? discountType : null,
      discount_value: discountValue && !isNaN(parseFloat(discountValue)) ? Number(parseFloat(discountValue)) : 0,
      discount_amount: Number(discountAmount) || 0,
      total: Number(total) || 0,
      notes: null,
    };
    
    console.log('Pending sale data:', JSON.stringify(pendingSaleData));
    
    createPendingSale.mutate(pendingSaleData, {
      onSuccess: (data) => {
        toast.success(`Vente mise en attente (${data.reference}) - Expire dans ${data.expires_in_hours}h`);
        // Vider le panier
        setCart([]);
        setSelectedCustomer('');
        setCustomerSearch('');
        setDiscountType('percent');
        setDiscountValue('');
        handleSaleDialogChange(false);
      },
      onError: (error) => {
        const detail = error.response?.data?.detail;
        let errorMessage = 'Erreur lors de la mise en attente';
        if (typeof detail === 'string') {
          errorMessage = detail;
        } else if (Array.isArray(detail) && detail.length > 0) {
          errorMessage = detail[0]?.msg || errorMessage;
        }
        toast.error(errorMessage);
      }
    });
  };
  
  // Reprendre une vente en attente
  const handleResumePendingSale = (pendingSale) => {
    // Charger les items dans le panier (le cart utilise 'price', pas 'unit_price')
    const cartItems = pendingSale.items.map(item => {
      const product = products.find(p => p.id === item.product_id);
      return {
        product_id: item.product_id,
        name: item.product_name,
        price: item.unit_price,
        quantity: item.quantity,
        max_stock: product ? sellableStock(product) : item.quantity,
        sold_by_weight: product?.sold_by_weight || false,
        unit_abbr: product?.unit_abbr || (product?.sold_by_weight ? 'kg' : 'unité'),
      };
    });
    
    setCart(cartItems);
    setSelectedCustomer(pendingSale.customer_id || '');
    setCustomerSearch(pendingSale.customer_name || '');
    
    // Charger les remises
    if (pendingSale.discount_type) {
      setDiscountType(pendingSale.discount_type);
      setDiscountValue(pendingSale.discount_value?.toString() || '');
    } else {
      setDiscountType('percent');
      setDiscountValue('');
    }
    
    // Annuler la vente en attente (elle sera recréée ou finalisée)
    cancelPendingSale.mutate(pendingSale.id, {
      onSuccess: () => {
        toast.info(`Vente ${pendingSale.reference} chargée dans le panier`);
        setShowPendingSalesDialog(false);
        setShowDialog(true);
      },
      onError: () => {
        // Même si l'annulation échoue, on continue
        toast.info(`Vente ${pendingSale.reference} chargée dans le panier`);
        setShowPendingSalesDialog(false);
        setShowDialog(true);
      }
    });
  };
  
  // Annuler une vente en attente
  const handleCancelPendingSale = async (pendingSale) => {
    if (await confirm({ title: 'Annuler la vente en attente ?', description: `La vente ${pendingSale.reference} sera supprimée et les articles remis en stock.`, confirmLabel: 'Annuler la vente', cancelLabel: 'Retour', destructive: true })) {
      cancelPendingSale.mutate(pendingSale.id, {
        onSuccess: () => {
          toast.success(`Vente ${pendingSale.reference} annulée`);
        },
        onError: (error) => {
          toast.error(error.response?.data?.detail || 'Erreur lors de l\'annulation');
        }
      });
    }
  };
  
  // Formater le temps restant
  const formatTimeRemaining = (minutes) => {
    if (minutes <= 0) return 'Expirée';
    if (minutes < 60) return `${minutes} min`;
    const hours = Math.floor(minutes / 60);
    const mins = minutes % 60;
    return `${hours}h ${mins}min`;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    
    if (cart.length === 0) {
      toast.error('Le panier est vide');
      return;
    }

    // Valider les détails de paiement
    if (!validatePaymentDetails()) {
      return;
    }
    
    // Validation des champs obligatoires Mobile Money
    if (isMobileMoneyPayment) {
      const recipientNumber = paymentMethod === 'orange_money' ? paymentDetails.orange_money_sender_number : paymentDetails.mtn_money_sender_number;
      const ticketRef = paymentMethod === 'orange_money' ? paymentDetails.orange_money_ticket_ref : paymentDetails.mtn_money_ticket_ref;
      
      if (!recipientNumber || recipientNumber.trim() === '') {
        toast.error('Veuillez saisir le numéro destinataire');
        return;
      }
      if (!ticketRef || ticketRef.trim() === '') {
        toast.error('Veuillez saisir la référence du paiement marchand');
        return;
      }
    }
    
    const total = calculateTotal();

    // Validation pour le paiement mixte (2 modes)
    if (useMixedPayment) {
      if (!secondPaymentMethod) {
        toast.error('Veuillez sélectionner le second mode de paiement');
        return;
      }
      
      const totalPayments = (parseFloat(firstPaymentAmount) || 0) + (parseFloat(secondPaymentAmount) || 0);
      if (Math.abs(totalPayments - total) > 1) {
        toast.error(`Le total des paiements (${formatAmount(totalPayments)}) ne correspond pas au montant de la vente (${formatAmount(total)})`);
        return;
      }

      const secondMethodDef = paymentMethods.find(m => m.code === secondPaymentMethod);
      for (const field of (secondMethodDef?.required_fields || [])) {
        if (!field.required) continue;
        const value = (secondPaymentDetails[`${secondPaymentMethod}_${field.name}`] || '').toString().trim();
        if (!value) {
          toast.error(`${secondMethodDef.name} : veuillez saisir ${field.label}`);
          return;
        }
      }
    }
    
    // Validation spéciale pour le paiement par dette
    const mixedDebt = useMixedPayment && isDebtMethod(secondPaymentMethod) ? (parseFloat(secondPaymentAmount) || 0) : 0;
    if (isDebtMethod(paymentMethod) || useDebtPayment || mixedDebt > 0) {
      // Un client doit être sélectionné
      if (!selectedCustomer || selectedCustomer === 'none') {
        toast.error('Veuillez sélectionner un client pour une vente à crédit');
        return;
      }
      
      // Vérifier le crédit disponible
      if (!customerCredit) {
        toast.error('Impossible de vérifier le crédit du client');
        return;
      }
      
      if (!customerCredit.can_use_credit) {
        toast.error(`${customerCredit.customer_name} n'est pas autorisé à acheter à crédit`);
        return;
      }
      
      if (requestedDebt > customerCredit.available_credit) {
        toast.error(`Crédit insuffisant. Disponible: ${formatAmount(customerCredit.available_credit)}`);
        return;
      }
    }

    // Prise en charge assurance
    const insuranceActive = insuredSale;
    if (insuranceActive) {
      if (useMixedPayment) {
        toast.error('Le paiement mixte n\'est pas disponible avec une prise en charge assurance');
        return;
      }
      const rate = parseFloat(saleInsurance.member?.coverage_rate ?? saleInsurance.rate);
      if (Number.isNaN(rate) || rate < 0 || rate > 100) {
        toast.error("Taux invalide sur la carte de l'assuré (0 à 100 %)");
        return;
      }
    }

    const subtotal = calculateSubtotal();
    const discountAmount = calculateDiscountAmount();

    if (!isAdmin && calculateManualDiscountAmount() + calculateProductDiscounts() > subtotal * STAFF_DISCOUNT_MAX_RATE + 1) {
      toast.error('Remise limitée à 5 % du prix de vente', { description: "Réduisez la remise ou demandez à l'administrateur." });
      return;
    }

    // Préparer les détails de paiement selon le mode - DYNAMIQUE
    let paymentDetailsData = null;
    const selectedMethod = paymentMethods.find(m => m.code === paymentMethod);
    
    if (selectedMethod && selectedMethod.required_fields && selectedMethod.required_fields.length > 0) {
      paymentDetailsData = {};
      for (const field of selectedMethod.required_fields) {
        const fieldKey = `${paymentMethod}_${field.name}`;
        paymentDetailsData[field.name] = paymentDetails[fieldKey] || '';
      }
    }

    // Préparer les détails du second paiement si paiement mixte (2 modes)
    let secondPaymentDetailsData = null;
    if (useMixedPayment && secondPaymentMethod) {
      const secondMethod = paymentMethods.find(m => m.code === secondPaymentMethod);
      if (secondMethod && secondMethod.required_fields && secondMethod.required_fields.length > 0) {
        secondPaymentDetailsData = {};
        for (const field of secondMethod.required_fields) {
          const fieldKey = `${secondPaymentMethod}_${field.name}`;
          secondPaymentDetailsData[field.name] = secondPaymentDetails[fieldKey] || '';
        }
      }
      
      // Validation: vérifier que les montants des paiements mixtes égalent le total
      const firstAmount = parseFloat(firstPaymentAmount) || 0;
      const secondAmount = parseFloat(secondPaymentAmount) || 0;
      const totalPayments = firstAmount + secondAmount;
      
      if (Math.abs(totalPayments - total) > 1) {
        toast.error(`Les montants des paiements (${formatAmount(totalPayments)}) ne correspondent pas au total (${formatAmount(total)})`);
        return;
      }
    }
    
    // Calculer les montants pour le paiement
    let amountPaid = total;
    let debtAmountValue = 0;
    
    if (isDebtMethod(paymentMethod)) {
      // Tout en dette
      amountPaid = 0;
      debtAmountValue = total;
    } else if (useDebtPayment && debtAmount) {
      // Paiement avec dette partielle
      debtAmountValue = parseFloat(debtAmount) || 0;
      amountPaid = total - debtAmountValue;
    }

    // Construire les données de vente
    const saleData = {
      customer_id: selectedCustomer && selectedCustomer !== 'none' ? selectedCustomer : null,
      items: cart.map(({ product_id, name, price, quantity, discount_type: itemDiscountType, discount_value: itemDiscountValue, discount_amount: itemDiscountAmount, discount_reason }) => ({ 
        product_id, 
        product_name: name,
        unit_price: price, 
        quantity,
        subtotal: price * quantity,
        // Rabais par produit
        discount_type: itemDiscountType || null,
        discount_value: itemDiscountValue || 0,
        discount_amount: itemDiscountAmount || 0,
        discount_reason: discount_reason || null,
        final_subtotal: (price * quantity) - (itemDiscountAmount || 0)
      })),
      subtotal: subtotal,
      // Rabais global (manuel)
      discount_type: discountValue ? discountType : null,
      discount_value: discountValue ? parseFloat(discountValue) : 0,
      discount_amount: calculateManualDiscountAmount(),
      // Code promo
      promo_code: promoCodeValidation ? promoCode : null,
      promo_discount_amount: promoCodeValidation?.discount_amount || 0,
      // Rabais automatiques
      automatic_discounts: automaticDiscounts.map(d => ({
        rule_id: d.rule_id,
        rule_name: d.rule_name,
        discount_amount: d.discount_amount
      })),
      automatic_discount_amount: calculateAutomaticDiscountAmount(),
      // Total des rabais
      total_discount_amount: discountAmount,
      total: total,
      // Paiement principal - garder le vrai mode même pour paiement mixte
      payment_method: paymentMethod,
      payment_details: paymentDetailsData,
      amount_paid: amountPaid,
      debt_amount: debtAmountValue,
      insurance: insuranceActive ? { member_id: saleInsurance.member.id, dependent_id: saleInsurance.dependent_id || null, coverage_rate: parseFloat(saleInsurance.rate) } : null,
    };

    // Ajouter les infos du paiement mixte (2 modes)
    if (useMixedPayment && secondPaymentMethod) {
      saleData.is_split_payment = true;
      saleData.split_payments = [
        {
          method: paymentMethod,
          amount: parseFloat(firstPaymentAmount) || 0,
          details: paymentDetailsData
        },
        {
          method: secondPaymentMethod,
          amount: parseFloat(secondPaymentAmount) || 0,
          details: secondPaymentDetailsData
        }
      ];
    }

    const content = JSON.stringify(saleData);
    if (saleAttemptRef.current?.content !== content) {
      saleAttemptRef.current = { content, id: uuidv4() };
    }
    saleData.client_id = saleAttemptRef.current.id;

    if (isOnline) {
      createSale.mutate(saleData, {
        onSuccess: async (newSale) => {
          saleAttemptRef.current = null;
          await addItem('sales', newSale);
          setCart([]);
          setSelectedCustomer('');
          setCustomerSearch('');
          setPaymentMethod('cash');
          setDiscountType('percent');
          setDiscountValue('');
          setUseMixedPayment(false);
          setSecondPaymentMethod('');
          setFirstPaymentAmount('');
          setSecondPaymentAmount('');
          setUseDebtPayment(false);
          setDebtAmount('');
          setSaleInsurance({ enabled: false, dependent_id: '', rate: '', member: null });
          resetPaymentDetails();
          setProductSearch('');
          // Réinitialiser les nouveaux états de rabais
          setPromoCode('');
          setPromoCodeValidation(null);
          setPromoCodeError('');
          setAutomaticDiscounts([]);
          setShowProductDiscount(null);
          handleSaleDialogChange(false);
          if (newSale.insurance?.covered_amount > 0) {
            toast.success(`Vente enregistrée : ${formatAmount(newSale.insurance.covered_amount)} pris en charge par ${newSale.insurance.insurer_name}`);
          } else if (newSale.insurance?.message) {
            toast.warning(newSale.insurance.message);
          }
          if (newSale.has_debt) {
            toast.success(`Vente enregistrée avec ${formatAmount(newSale.debt_amount)} en dette`);
          } else if (newSale.is_split_payment) {
            toast.success('Vente enregistrée avec paiement mixte');
          }
          if (appSettings?.receipt_print_prompt === false) {
            handlePrintReceipt(newSale);
          } else {
            setReceiptSale(newSale);
          }
        },
        onError: async (error) => {
          if (isServerUnreachable(error)) {
            await saveSaleOffline(saleData);
            return;
          }
          toast.error(error.response?.data?.detail || 'Erreur lors de la vente');
        },
      });
    } else {
      await saveSaleOffline(saleData);
    }
  };

  // Serveur injoignable : la vente est gardée sur ce poste et partira toute seule
  const saveSaleOffline = async (saleData) => {
    if (savingSaleRef.current) return; // double-clic
    if (useMixedPayment || useDebtPayment || isDebtMethod(paymentMethod)) {
      toast.error('Vente non confirmée : serveur injoignable', {
        description: 'Les ventes à crédit et paiements mixtes ne sont pas disponibles hors ligne. Le panier est conservé : réessayez sans le modifier, la vente ne sera pas comptée deux fois.',
        duration: 10000
      });
      return;
    }
    savingSaleRef.current = true;
    try {
      await createOfflineSale(saleData, products);
      saleAttemptRef.current = null;
      refreshSyncStatus();
      toast.warning('Vente enregistrée localement (hors-ligne)', {
        description: 'Elle sera synchronisée au retour de la connexion',
        icon: <WifiOff className="w-4 h-4" />
      });
      setCart([]);
      setSelectedCustomer('');
      setCustomerSearch('');
      setPaymentMethod('cash');
      setDiscountType('percent');
      setDiscountValue('');
      setUseMixedPayment(false);
      setSecondPaymentMethod('');
      setFirstPaymentAmount('');
      setSecondPaymentAmount('');
      setUseDebtPayment(false);
      setDebtAmount('');
      resetPaymentDetails();
      setProductSearch('');
      setSaleInsurance({ enabled: false, dependent_id: '', rate: '', member: null });
      setPromoCode('');
      setPromoCodeValidation(null);
      setPromoCodeError('');
      setAutomaticDiscounts([]);
      setShowProductDiscount(null);
      handleSaleDialogChange(false);
    } catch (offlineError) {
      toast.error('Vente non enregistrée sur ce poste', { description: offlineError.message, duration: 10000 });
    } finally {
      savingSaleRef.current = false;
    }
  };

  const handlePrintReceipt = (sale, cashReceived, { duplicate = false } = {}) => {
    const ok = printReceipt({
      duplicate,
      sale: cashReceived != null ? { ...sale, cash_received: cashReceived } : sale,
      settings: appSettings,
      agentCode: user?.employee_code,
      customerName: sale.customer_id ? getCustomerName(sale.customer_id) : '',
      formatAmount,
    });
    if (!ok) toast.error('Fenêtre d\'impression bloquée : autorisez les pop-ups pour ce site');
    setReceiptSale(null);
  };

  const handleViewDetails = async (sale) => {
    setSelectedSale(sale);
    setShowDetailDialog(true);
    if ((sale.insurance_amount || 0) > 0 && !sale.insurance) {
      try {
        const { data } = await api.get(`/sales/${sale.id}`);
        setSelectedSale((cur) => (cur?.id === sale.id ? { ...cur, insurance: data.insurance } : cur));
      } catch (e) { /* détail assurance indisponible */ }
    }
  };

  const generateSalePDF = (sale) => openSaleInvoice({
    sale, settings: appSettings, agentCode: user?.employee_code, customerName: getCustomerName(sale.customer_id), formatAmount, getPaymentLabel,
  });

  // Fonction pour ouvrir le dialogue de retour
  const handleReturnClick = async (sale) => {
    setSelectedSale(sale);
    
    try {
      // Vérifier l'éligibilité au retour (délai)
      const eligibilityRes = await api.get(`/returns/check-eligibility/${sale.id}`);
      const eligibility = eligibilityRes.data;
      
      if (!eligibility.is_eligible) {
        toast.error(eligibility.message);
        return;
      }
      
      // Charger les retours existants pour cette vente
      const returnsRes = await api.get(`/returns/sale/${sale.id}`);
      const existingReturns = returnsRes.data;
      
      // Calculer les quantités déjà retournées par produit
      const returnedQuantities = {};
      existingReturns.forEach(ret => {
        ret.items.forEach(item => {
          returnedQuantities[item.product_id] = (returnedQuantities[item.product_id] || 0) + item.quantity;
        });
      });
      const round3 = (n) => Math.round(n * 1000) / 1000;
      
      // Initialiser les articles de retour avec quantité 0
      // Adapter les noms de champs: product_name -> name, unit_price -> price
      // Un même produit vendu sur plusieurs lignes : une seule ligne de retour
      const byProduct = {};
      sale.items.forEach(item => {
        const line = byProduct[item.product_id];
        if (line) {
          line.sold_quantity = round3(line.sold_quantity + item.quantity);
          return;
        }
        byProduct[item.product_id] = {
          product_id: item.product_id,
          name: item.product_name || item.name,
          price: item.unit_price || item.price || 0,
          sold_quantity: item.quantity,
          returned_quantity: round3(returnedQuantities[item.product_id] || 0),
          return_quantity: 0
        };
      });
      const items = Object.values(byProduct).map(line => ({
        ...line,
        decimal: products.find(p => p.id === line.product_id)?.sold_by_weight || !Number.isInteger(line.sold_quantity)
      }));
      
      setReturnItems(items);
      setReturnReason('');
      setShowReturnDialog(true);
      
      // Afficher un message informatif sur le délai restant
      if (eligibility.days_remaining <= 1) {
        toast.warning(`Attention: ${eligibility.days_remaining} jour(s) restant(s) pour effectuer un retour`);
      }
    } catch (error) {
      console.error('Error checking return eligibility:', error);
      const errorMessage = error.response?.data?.detail || 'Erreur lors de la vérification';
      toast.error(errorMessage);
    }
  };

  // Mettre à jour la quantité de retour
  const updateReturnQuantity = (productId, quantity) => {
    setReturnItems(returnItems.map(item => {
      if (item.product_id === productId) {
        const maxReturn = Math.round((item.sold_quantity - item.returned_quantity) * 1000) / 1000;
        const newQty = Math.max(0, Math.min(quantity, maxReturn));
        return { ...item, return_quantity: newQty };
      }
      return item;
    }));
  };

  // Montants calculés par le serveur : prix réellement payé, dette du client, part assureur
  useEffect(() => {
    if (!showReturnDialog || !selectedSale) { setReturnSplit(null); return; }
    const items = returnItems.filter(i => i.return_quantity > 0).map(i => ({ product_id: i.product_id, quantity: i.return_quantity }));
    if (items.length === 0) { setReturnSplit(null); return; }
    const t = setTimeout(async () => {
      try {
        const { data } = await api.post('/returns/preview', { sale_id: selectedSale.id, items, reason: returnReason || '-' });
        setReturnSplit(data);
      } catch { setReturnSplit(null); }
    }, 250);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [returnItems, showReturnDialog, selectedSale?.id]);

  const calculateRefundTotal = () => {
    return returnItems.reduce((sum, item) => sum + (item.price * item.return_quantity), 0);
  };

  // Soumettre le retour
  const handleReturnSubmit = async () => {
    const itemsToReturn = returnItems.filter(item => item.return_quantity > 0);
    
    if (itemsToReturn.length === 0) {
      toast.error('Veuillez sélectionner au moins un article à retourner');
      return;
    }

    if (!returnReason.trim()) {
      toast.error('Le motif du retour est obligatoire');
      return;
    }
    
    createReturn.mutate(
      {
        sale_id: selectedSale.id,
        items: itemsToReturn.map(item => ({
          product_id: item.product_id,
          quantity: item.return_quantity
        })),
        reason: returnReason.trim()
      },
      {
        onSuccess: (res) => {
          if (res?.debt_refund > 0) {
            toast.info(`${formatAmount(res.debt_refund)} déduits de la dette du client, ${formatAmount(res.total_refund)} à rendre`, { duration: 8000 });
          }
          if (res?.insurer_refund > 0) {
            toast.info(`Part assureur : ${formatAmount(res.insurer_refund)} ${res.insurer_credit > 0 ? 'enregistrée en avoir (déduite du prochain bordereau)' : 'déduite de la créance assureur'}`, { duration: 8000 });
          }
          setShowReturnDialog(false);
          setSelectedSale(null);
        },
      }
    );
  };

  const getCustomerName = (customerId) => {
    if (!customerId) return 'Client anonyme';
    const customer = customers.find(c => c.id === customerId);
    return customer?.name || 'Client inconnu';
  };

  // Mapping des icônes lucide-react par nom
  const iconMap = {
    'banknote': Banknote,
    'credit-card': CreditCard,
    'smartphone': Smartphone,
    'file-check': FileCheck,
    'wallet': Wallet,
    'circle-dollar-sign': CircleDollarSign,
  };

  const getPaymentIcon = (methodCode) => {
    // D'abord chercher dans les méthodes chargées depuis l'API
    const method = paymentMethods.find(m => m.code === methodCode);
    if (method && method.icon) {
      const IconComponent = iconMap[method.icon] || Banknote;
      return <IconComponent className="w-4 h-4" />;
    }
    // Fallback pour rétro-compatibilité
    switch (methodCode) {
      case 'card': return <CreditCard className="w-4 h-4" />;
      case 'check': return <FileCheck className="w-4 h-4" />;
      case 'orange_money': return <Smartphone className="w-4 h-4" />;
      case 'mtn_money': return <Smartphone className="w-4 h-4" />;
      default: return <Banknote className="w-4 h-4" />;
    }
  };

  const getPaymentLabel = (methodCode) => {
    // D'abord chercher dans les méthodes chargées depuis l'API
    const method = paymentMethods.find(m => m.code === methodCode);
    if (method) {
      return method.name;
    }
    // Fallback pour rétro-compatibilité
    switch (methodCode) {
      case 'card': return 'Carte bancaire';
      case 'check': return 'Chèque';
      case 'orange_money': return 'Orange Money';
      case 'mtn_money': return 'MTN Money';
      default: return 'Espèces';
    }
  };

  // Obtenir les styles du badge agent selon le rôle
  const getAgentBadgeStyles = (role) => {
    switch (role) {
      case 'admin':
        return 'bg-purple-100 text-purple-800 border border-purple-200';
      case 'pharmacien':
        return 'bg-teal-100 text-teal-800 border border-teal-200';
      case 'caissier':
        return 'bg-amber-100 text-amber-800 border border-amber-200';
      case 'migrated':
        return 'bg-blue-50 text-blue-600 border border-blue-200';
      default:
        return 'bg-slate-100 text-slate-600 border border-slate-200';
    }
  };

  // Filtrer les produits : uniquement actifs et correspondant à la recherche
  const filteredProducts = searchProducts(products, productSearch);

  // Handle barcode scan
  const handleBarcodeScan = (barcode) => {
    const product = products.find(p => p.barcode === barcode);
    if (product) {
      addToCart(product);
    } else {
      toast.error(`Aucun produit trouvé avec le code-barres: ${barcode}`);
    }
    setShowBarcodeScanner(false);
  };

  const filteredCustomers = customers
    .filter((c) => c.is_active !== false) // Exclure les clients inactifs
    .filter((c) =>
      c.name?.toLowerCase().includes(customerSearch.toLowerCase()) ||
      c.phone?.includes(customerSearch)
    );

  // Les ventes sont déjà filtrées côté serveur via l'API
  const filteredSales = sales;

  // Loading state avec skeleton shimmer
  if (salesLoading && sales.length === 0) {
    return (
      <Layout>
        <SkeletonSalesPage />
      </Layout>
    );
  }

  return (
    <Layout>
      <div className="space-y-6" data-testid="sales-page">
        {/* Header responsive */}
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div>
            <h1 className="text-2xl sm:text-4xl font-bold text-slate-900 mb-1 sm:mb-2" style={{ fontFamily: 'Manrope, sans-serif' }}>
              Ventes
            </h1>
            <p className="text-sm sm:text-base text-slate-600" style={{ fontFamily: 'Inter, sans-serif' }}>
              Gestion des ventes et facturation
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 sm:gap-3">
            {/* Bouton Ventes en attente avec badge */}
            <Button 
              variant="outline" 
              size="sm"
              onClick={() => {
                if (!isWithinScheduledHours) {
                  toast.error('Accès restreint', {
                    description: shiftEligibility?.reason || 'Vous êtes hors de vos horaires de travail'
                  });
                  return;
                }
                setShowPendingSalesDialog(true);
              }}
              className={`rounded-full relative ${!isWithinScheduledHours ? 'opacity-50 cursor-not-allowed' : ''}`}
              data-testid="pending-sales-button"
              title={!isWithinScheduledHours ? (shiftEligibility?.reason || 'Hors horaires de travail') : ''}
            >
              <Pause className="w-4 h-4 sm:mr-2" strokeWidth={1.5} />
              <span className="hidden sm:inline">En attente</span>
              {pendingSalesCount?.count > 0 && (
                <span className="absolute -top-2 -right-2 bg-amber-500 text-white text-xs font-bold rounded-full w-5 h-5 flex items-center justify-center">
                  {pendingSalesCount.count}
                </span>
              )}
            </Button>
            <Button 
              variant="outline"
              size="sm"
              onClick={() => {
                if (!isWithinScheduledHours) {
                  toast.error('Accès restreint', {
                    description: shiftEligibility?.reason || 'Vous êtes hors de vos horaires de travail'
                  });
                  return;
                }
                setShowHistoryDialog(true);
                refetchHistory(); // la liste date de l'ouverture de la page
              }}
              data-testid="history-button"
              className={`rounded-full ${!isWithinScheduledHours ? 'opacity-50 cursor-not-allowed' : ''}`}
              title={!isWithinScheduledHours ? (shiftEligibility?.reason || 'Hors horaires de travail') : ''}
            >
              <History className="w-4 h-4 sm:mr-2" strokeWidth={1.5} />
              <span className="hidden sm:inline">Historique</span>
            </Button>
            <Dialog open={showDialog} onOpenChange={handleSaleDialogChange}>
              <DialogTrigger asChild>
                <Button 
                  data-testid="new-sale-button" 
                  size="sm"
                  className="bg-teal-700 hover:bg-teal-800 rounded-full"
                  disabled={!canOperate}
                  title={!canOperate ? shiftBlockReason : ""}
                >
                  <Plus className="w-4 h-4 sm:mr-2" strokeWidth={1.5} />
                  <span className="hidden sm:inline">Nouvelle vente</span>
                  <span className="sm:hidden">Vente</span>
                </Button>
              </DialogTrigger>
            <DialogContent className="max-w-4xl max-h-[90vh] overflow-y-auto">
              <DialogHeader>
                <DialogTitle style={{ fontFamily: 'Manrope, sans-serif' }}>Nouvelle vente</DialogTitle>
              </DialogHeader>
              <form onSubmit={handleSubmit} className="space-y-6" data-testid="sale-form">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  {/* Client Search */}
                  <div className="relative">
                    <Label htmlFor="customer">Client (optionnel)</Label>
                    <div className="relative mt-1">
                      <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 text-slate-400 w-4 h-4" strokeWidth={1.5} />
                      <Input
                        placeholder="Rechercher un client par nom ou téléphone..."
                        value={customerSearch}
                        onChange={(e) => {
                          setCustomerSearch(e.target.value);
                          setShowCustomerDropdown(true);
                          if (!e.target.value) {
                            setSelectedCustomer('');
                          }
                        }}
                        onFocus={() => setShowCustomerDropdown(true)}
                        data-testid="customer-search-input"
                        tabIndex={1}
                        autoFocus
                        className="pl-9"
                      />
                    </div>
                    {showCustomerDropdown && customerSearch && filteredCustomers.length > 0 && (
                      <div className="absolute z-50 w-full mt-1 max-h-48 overflow-y-auto bg-white border border-slate-200 rounded-lg shadow-lg">
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedCustomer('');
                            setCustomerSearch('');
                            setShowCustomerDropdown(false);
                          }}
                          className="w-full text-left px-4 py-2 hover:bg-slate-50 text-slate-500 border-b border-slate-100"
                        >
                          Aucun client (vente anonyme)
                        </button>
                        {filteredCustomers.map((customer) => (
                          <button
                            key={customer.id}
                            type="button"
                            onClick={() => {
                              setSelectedCustomer(customer.id);
                              setCustomerSearch(customer.name);
                              setShowCustomerDropdown(false);
                            }}
                            data-testid={`select-customer-${customer.id}`}
                            className="w-full text-left px-4 py-2 hover:bg-slate-50 transition-colors"
                          >
                            <p className="font-medium text-slate-900">{customer.name}</p>
                            {customer.phone && (
                              <p className="text-sm text-slate-500">{customer.phone}</p>
                            )}
                          </button>
                        ))}
                      </div>
                    )}
                    {selectedCustomer && (
                      <p className="mt-1 text-sm text-teal-600">
                        ✓ Client sélectionné: {customers.find(c => c.id === selectedCustomer)?.name}
                      </p>
                    )}
                    {selectedCustomer && selectedCustomer !== 'none' && (
                      <div className="mt-2">
                        <CreditLimitAlert
                          credit={customerCredit}
                          requestedDebt={requestedDebt}
                          formatAmount={formatAmount}
                        />
                      </div>
                    )}
                  </div>
                  {selectedCustomer && selectedCustomer !== 'none' && (
                    <SaleInsuranceBlock
                      customerId={selectedCustomer}
                      cart={cart}
                      products={products}
                      total={calculateTotal()}
                      value={saleInsurance}
                      onChange={setSaleInsurance}
                      formatAmount={formatAmount}
                      disabled={useMixedPayment}
                    />
                  )}
                  <div>
                    <Label htmlFor="payment">Mode de paiement</Label>
                    <Select value={paymentMethod} onValueChange={(value) => {
                      setPaymentMethod(value);
                      resetPaymentDetails(); // Réinitialiser les détails lors du changement
                    }}>
                      <SelectTrigger data-testid="payment-select" className="mt-1" tabIndex={2}>
                        <SelectValue placeholder="Sélectionner un mode de paiement" />
                      </SelectTrigger>
                      <SelectContent>
                        {paymentMethodsLoading ? (
                          <SelectItem value="loading" disabled>Chargement...</SelectItem>
                        ) : paymentMethods.length === 0 ? (
                          <SelectItem value="cash">Espèces</SelectItem>
                        ) : (
                          paymentMethods
                            .filter(method => !method.admin_only || user?.role === 'admin')
                            .map((method) => (
                            <SelectItem key={method.code} value={method.code}>
                              <div className="flex items-center gap-2">
                                {getPaymentIcon(method.code)}
                                {method.name}
                              </div>
                            </SelectItem>
                          ))
                        )}
                      </SelectContent>
                    </Select>
                  </div>
                </div>

                <PaymentDetailFields method={paymentMethods.find(m => m.code === paymentMethod)} values={paymentDetails}
                  onChange={setPaymentDetails} icon={getPaymentIcon(paymentMethod)} testPrefix="payment-field-" />

                {/* Section Paiement Mixte (2 modes de paiement) - visible si au moins 1 produit */}
                {!isDebtMethod(paymentMethod) && cart.length > 0 && (
                  <div className="p-4 bg-indigo-50 rounded-lg border border-indigo-200 space-y-3">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2 text-indigo-700">
                        <CircleDollarSign className="w-4 h-4" />
                        <span className="text-sm font-medium">Paiement Mixte (2 modes)</span>
                      </div>
                      <label className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={useMixedPayment}
                          onChange={(e) => {
                            setUseMixedPayment(e.target.checked);
                            if (!e.target.checked) {
                              setSecondPaymentMethod('');
                              setFirstPaymentAmount('');
                              setSecondPaymentAmount('');
                            } else {
                              // Pré-remplir le premier montant à 50% du total
                              setFirstPaymentAmount(Math.round(calculateTotal() / 2).toString());
                            }
                          }}
                          className="w-4 h-4 rounded border-indigo-300 text-indigo-600 focus:ring-indigo-500"
                        />
                        <span className="text-sm text-indigo-700">Activer</span>
                      </label>
                    </div>
                    
                    {useMixedPayment && (
                      <div className="space-y-4">
                        <p className="text-xs text-indigo-600">
                          Divisez le paiement entre 2 modes différents
                        </p>
                        
                        {/* Premier mode de paiement */}
                        <div className="p-3 bg-white rounded-lg border border-indigo-100">
                          <div className="flex items-center gap-2 mb-2">
                            <span className="w-5 h-5 rounded-full bg-indigo-600 text-white text-xs flex items-center justify-center font-medium">1</span>
                            <span className="text-sm font-medium text-slate-700">
                              {paymentMethods.find(m => m.code === paymentMethod)?.name || 'Premier mode'}
                            </span>
                          </div>
                          <div className="flex items-center gap-2">
                            <Input
                              type="number"
                              min="0"
                              max={calculateTotal()}
                              value={firstPaymentAmount}
                              onChange={(e) => setFirstPaymentAmount(e.target.value)}
                              placeholder="Montant"
                              className="flex-1"
                            />
                            <span className="text-sm text-slate-500 whitespace-nowrap">GNF</span>
                          </div>
                        </div>

                        {/* Second mode de paiement */}
                        <div className="p-3 bg-white rounded-lg border border-indigo-100">
                          <div className="flex items-center gap-2 mb-2">
                            <span className="w-5 h-5 rounded-full bg-indigo-600 text-white text-xs flex items-center justify-center font-medium">2</span>
                            <span className="text-sm font-medium text-slate-700">Second mode</span>
                          </div>
                          <Select
                            value={secondPaymentMethod}
                            onValueChange={(value) => setSecondPaymentMethod(value)}
                          >
                            <SelectTrigger className="mb-2">
                              <SelectValue placeholder="Choisir le second mode" />
                            </SelectTrigger>
                            <SelectContent>
                              {paymentMethods
                                .filter(m => m.code !== paymentMethod)
                                .filter(method => !method.admin_only || user?.role === 'admin')
                                .map((method) => (
                                  <SelectItem key={method.code} value={method.code}>
                                    <div className="flex items-center gap-2">
                                      {getPaymentIcon(method.code)}
                                      {method.name}
                                    </div>
                                  </SelectItem>
                                ))}
                            </SelectContent>
                          </Select>
                          
                          {secondPaymentMethod && (
                            <div className="flex items-center gap-2">
                              <Input
                                type="number"
                                min="0"
                                value={secondPaymentAmount}
                                readOnly
                                className="flex-1 bg-slate-50"
                              />
                              <span className="text-sm text-slate-500 whitespace-nowrap">GNF</span>
                            </div>
                          )}
                        </div>

                        <PaymentDetailFields method={paymentMethods.find(m => m.code === secondPaymentMethod)} values={secondPaymentDetails}
                          onChange={setSecondPaymentDetails} icon={getPaymentIcon(secondPaymentMethod)} testPrefix="second-payment-field-" compact />

                        {/* Résumé du paiement mixte */}
                        {secondPaymentMethod && (
                          <div className="p-3 bg-indigo-100 rounded-lg">
                            <p className="text-xs font-medium text-indigo-800 mb-2">Résumé du paiement</p>
                            <div className="space-y-1 text-sm">
                              <div className="flex justify-between text-indigo-700">
                                <span>{paymentMethods.find(m => m.code === paymentMethod)?.name}:</span>
                                <span className="font-medium">{formatAmount(parseFloat(firstPaymentAmount) || 0)}</span>
                              </div>
                              <div className="flex justify-between text-indigo-700">
                                <span>{paymentMethods.find(m => m.code === secondPaymentMethod)?.name}:</span>
                                <span className="font-medium">{formatAmount(parseFloat(secondPaymentAmount) || 0)}</span>
                              </div>
                              <div className="flex justify-between text-indigo-900 font-semibold border-t border-indigo-200 pt-1 mt-1">
                                <span>Total:</span>
                                <span>{formatAmount((parseFloat(firstPaymentAmount) || 0) + (parseFloat(secondPaymentAmount) || 0))}</span>
                              </div>
                              {Math.abs((parseFloat(firstPaymentAmount) || 0) + (parseFloat(secondPaymentAmount) || 0) - calculateTotal()) > 1 && (
                                <p className="text-xs text-red-600 mt-1">
                                  ⚠️ Le total ne correspond pas au montant de la vente ({formatAmount(calculateTotal())})
                                </p>
                              )}
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                )}

                {/* Alerte si mode Dette sélectionné */}
                {isDebtMethod(paymentMethod) && (
                  <div className="p-4 bg-red-50 rounded-lg border border-red-200 space-y-2">
                    <div className="flex items-center gap-2 text-red-700">
                      <Wallet className="w-4 h-4" />
                      <span className="text-sm font-medium">Vente 100% à crédit</span>
                    </div>
                    {!selectedCustomer || selectedCustomer === 'none' ? (
                      <p className="text-sm text-red-600">⚠️ Veuillez sélectionner un client</p>
                    ) : creditLoading ? (
                      <div className="flex items-center gap-2 text-sm text-red-600">
                        <Loader2 className="w-4 h-4 animate-spin" />
                        Vérification du crédit...
                      </div>
                    ) : customerCredit ? (
                      <div className="text-sm space-y-1">
                        <div className="flex justify-between text-red-700">
                          <span>Crédit disponible:</span>
                          <span className="font-semibold">{formatAmount(customerCredit.available_credit)}</span>
                        </div>
                        <div className="flex justify-between text-red-700">
                          <span>{clientDue < calculateTotal() ? 'À crédit (part du client) :' : 'À crédit :'}</span>
                          <span className="font-semibold" data-testid="credit-requested">{formatAmount(requestedDebt)}</span>
                        </div>
                        {requestedDebt > customerCredit.available_credit && (
                          <p className="text-red-600 font-medium">⚠️ Montant dépasse le crédit disponible!</p>
                        )}
                      </div>
                    ) : (
                      <p className="text-sm text-red-600">⚠️ Client non autorisé au crédit</p>
                    )}
                  </div>
                )}

                {/* Product Search */}
                <div>
                  <Label>Rechercher un produit (par nom ou code-barres)</Label>
                  <div className="relative mt-2 flex gap-2">
                    <div className="relative flex-1">
                      <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 text-slate-400 w-5 h-5" strokeWidth={1.5} />
                      <Input
                        placeholder="Rechercher par nom ou code-barres..."
                        value={productSearch}
                        onChange={(e) => setProductSearch(e.target.value)}
                        data-testid="product-search-input"
                        tabIndex={3}
                        className="pl-10"
                      />
                    </div>
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => setShowBarcodeScanner(true)}
                      className="shrink-0 border-teal-200 text-teal-700 hover:bg-teal-50 hover:border-teal-300"
                      title="Scanner un code-barres"
                      tabIndex={-1}
                    >
                      <ScanLine className="w-5 h-5" />
                    </Button>
                  </div>
                  {productSearch && filteredProducts.length > 0 && (
                    <div className="mt-2 max-h-48 overflow-y-auto border border-slate-200 rounded-lg">
                      {filteredProducts.slice(0, 8).map((product) => (
                        <button
                          key={product.id}
                          type="button"
                          onClick={() => addToCart(product)}
                          disabled={sellableStock(product) <= 0}
                          data-testid={`add-to-cart-${product.id}`}
                          className={`w-full text-left px-4 py-2 transition-colors flex justify-between items-center ${
                            sellableStock(product) <= 0 ? 'bg-slate-100 cursor-not-allowed' : 'hover:bg-slate-50'
                          }`}
                        >
                          <div>
                            <p className="font-medium text-slate-900">{product.name}</p>
                            <p className="text-xs text-slate-400">{product.barcode || 'Pas de code-barres'}</p>
                            <p className={`text-sm ${product.stock <= 0 ? 'text-red-500' : 'text-slate-500'}`}>
                              Stock: {product.stock} {product.stock <= 0 && '(Rupture)'}
                            </p>
                            <LotHint lot={sellableLots[product.id]} prefix="Lot" />
                          </div>
                          <p className="font-medium text-teal-700 whitespace-nowrap ml-3">{formatAmount(product.price)}</p>
                        </button>
                      ))}
                    </div>
                  )}
                  {productSearch && filteredProducts.length === 0 && (
                    <p className="mt-2 text-sm text-slate-500">Aucun produit trouvé pour &quot;{productSearch}&quot;</p>
                  )}
                </div>

                {/* Cart */}
                <div>
                  <Label>Panier ({cart.length} article{cart.length > 1 ? 's' : ''})</Label>
                  <div className="mt-2 space-y-2" data-testid="cart-items">
                    {cart.length === 0 ? (
                      <p className="text-slate-500 text-center py-4">Le panier est vide</p>
                    ) : (
                      cart.map((item, index) => (
                        <div key={item.product_id} className="p-3 bg-slate-50 rounded-lg">
                          <div className="flex flex-wrap sm:flex-nowrap items-center gap-x-3 gap-y-2">
                            <div className="w-full sm:w-auto sm:flex-1 min-w-0">
                              <p className="font-medium text-slate-900">
                                {item.name}
                                {item.sold_by_weight && (
                                  <span className="ml-1 text-xs text-sky-600 bg-sky-50 px-1 rounded">au poids</span>
                                )}
                              </p>
                              <p className="text-sm text-slate-500">
                                {formatAmount(item.price)} / {item.unit_abbr || (item.sold_by_weight ? 'kg' : 'unité')}
                              </p>
                              <LotHint lot={sellableLots[item.product_id]} prefix="Lot à prendre" testId={`lot-${item.product_id}`} />
                            </div>
                            <QuantityInput
                              decimal={item.sold_by_weight}
                              max={item.max_stock}
                              value={item.quantity}
                              onCommit={(qty) => updateQuantity(item.product_id, qty)}
                              className="w-20"
                              data-testid={`quantity-${item.product_id}`}
                            />
                            <p className="font-medium text-slate-900 flex-1 sm:flex-none sm:w-24 text-right">
                              {formatAmount(item.price * item.quantity)}
                            </p>
                            <button
                              type="button"
                              onClick={() => setShowProductDiscount(showProductDiscount === index ? null : index)}
                              className={`p-2 sm:p-1.5 rounded hover:bg-slate-200 ${item.discount_amount ? 'text-green-600' : 'text-slate-400'}`}
                              title="Appliquer un rabais"
                            >
                              <Tag className="w-4 h-4" />
                            </button>
                            <button
                              type="button"
                              onClick={() => removeFromCart(item.product_id)}
                              data-testid={`remove-${item.product_id}`}
                              className="p-2 sm:p-0 text-red-600 hover:text-red-700"
                            >
                              <X className="w-5 h-5" strokeWidth={1.5} />
                            </button>
                          </div>
                          
                          {/* Rabais par produit - Formulaire */}
                          {showProductDiscount === index && (
                            <div className="mt-3 p-3 bg-green-50 rounded-lg border border-green-200">
                              <ProductDiscountForm
                                item={item}
                                onApply={(type, value, reason) => applyProductDiscount(item.product_id, type, value, reason)}
                                onCancel={() => setShowProductDiscount(null)}
                              />
                            </div>
                          )}
                          
                          {/* Affichage du rabais appliqué */}
                          {item.discount_amount > 0 && showProductDiscount !== index && (
                            <div className="mt-2 flex items-center justify-between text-sm">
                              <span className="text-green-600 flex items-center gap-1">
                                <Tag className="w-3 h-3" />
                                Rabais: -{item.discount_type === 'percent' ? `${item.discount_value}%` : formatAmount(item.discount_value)}
                                {item.discount_reason && <span className="text-slate-500">({item.discount_reason})</span>}
                              </span>
                              <div className="flex items-center gap-2">
                                <span className="font-medium text-green-700">-{formatAmount(item.discount_amount)}</span>
                                <button
                                  type="button"
                                  onClick={() => removeProductDiscount(item.product_id)}
                                  className="text-red-400 hover:text-red-600"
                                >
                                  <X className="w-3 h-3" />
                                </button>
                              </div>
                            </div>
                          )}
                        </div>
                      ))
                    )}
                  </div>
                </div>

                {/* Rabais */}
                <div className="p-4 bg-amber-50 rounded-lg border border-amber-200">
                  <div className="flex items-center justify-between mb-3">
                    <Label className="text-sm font-medium text-amber-800">
                      Rabais Manuel
                      {!isAdmin && <span className="block text-xs font-normal text-amber-700" data-testid="staff-discount-limit">5 % maximum · 1 remise par jour</span>}
                    </Label>
                    <div className="flex gap-1 bg-amber-100 rounded-lg p-0.5">
                      <button tabIndex={-1}
                        type="button"
                        onClick={() => setDiscountType('percent')}
                        className={`px-2 py-1 text-xs rounded-md transition-colors ${
                          discountType === 'percent' 
                            ? 'bg-white text-amber-800 shadow-sm' 
                            : 'text-amber-600 hover:text-amber-800'
                        }`}
                      >
                        <Percent className="w-3 h-3 inline mr-1" />
                        %
                      </button>
                      <button tabIndex={-1}
                        type="button"
                        onClick={() => setDiscountType('amount')}
                        className={`px-2 py-1 text-xs rounded-md transition-colors ${
                          discountType === 'amount' 
                            ? 'bg-white text-amber-800 shadow-sm' 
                            : 'text-amber-600 hover:text-amber-800'
                        }`}
                      >
                        <DollarSign className="w-3 h-3 inline mr-1" />
                        Montant
                      </button>
                    </div>
                  </div>
                  <div className="flex items-center gap-3">
                    <Input tabIndex={-1}
                      type="number"
                      min="0"
                      max={discountType === 'percent' ? 100 : undefined}
                      step={discountType === 'percent' ? 1 : 100}
                      value={discountValue}
                      onChange={(e) => setDiscountValue(e.target.value)}
                      placeholder={discountType === 'percent' ? '0' : '0'}
                      className="w-32 bg-white"
                    />
                    <span className="text-sm text-amber-700">
                      {discountType === 'percent' ? '%' : appSettings?.currency || 'GNF'}
                    </span>
                    {calculateManualDiscountAmount() > 0 && (
                      <span className="ml-auto text-sm font-medium text-amber-800">
                        - {formatAmount(calculateManualDiscountAmount())}
                      </span>
                    )}
                  </div>
                  {discountType === 'percent' && parseFloat(discountValue) > 100 && (
                    <p className="text-xs text-red-600 mt-1">Le pourcentage ne peut pas dépasser 100%</p>
                  )}
                </div>

                {/* Code Promo */}
                <div className="p-4 bg-purple-50 rounded-lg border border-purple-200">
                  <div className="flex items-center gap-2 mb-3">
                    <Tag className="w-4 h-4 text-purple-600" />
                    <Label className="text-sm font-medium text-purple-800">Code Promo</Label>
                  </div>
                  <div className="flex items-center gap-2">
                    <Input tabIndex={-1}
                      value={promoCode}
                      onChange={(e) => {
                        setPromoCode(e.target.value.toUpperCase());
                        setPromoCodeValidation(null);
                        setPromoCodeError('');
                      }}
                      placeholder="PROMO2026"
                      className="flex-1 bg-white font-mono uppercase"
                      disabled={!!promoCodeValidation}
                    />
                    {promoCodeValidation ? (
                      <Button tabIndex={-1}
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={removePromoCode}
                        className="text-red-500 hover:text-red-700"
                      >
                        <X className="w-4 h-4" />
                      </Button>
                    ) : (
                      <Button tabIndex={-1}
                        type="button"
                        size="sm"
                        onClick={validatePromoCode}
                        disabled={promoCodeLoading || !promoCode.trim()}
                        className="bg-purple-600 hover:bg-purple-700"
                      >
                        {promoCodeLoading ? (
                          <Loader2 className="w-4 h-4 animate-spin" />
                        ) : (
                          'Valider'
                        )}
                      </Button>
                    )}
                  </div>
                  {promoCodeValidation && (
                    <div className="mt-2 p-2 bg-green-100 rounded-md flex items-center gap-2">
                      <CheckCircle className="w-4 h-4 text-green-600" />
                      <span className="text-sm text-green-700">
                        {promoCodeValidation.promo_code?.name}: -{formatAmount(promoCodeValidation.discount_amount)}
                      </span>
                    </div>
                  )}
                  {promoCodeError && (
                    <p className="text-xs text-red-600 mt-1">{promoCodeError}</p>
                  )}
                </div>

                {/* Rabais Automatiques */}
                {(automaticDiscounts.length > 0 || automaticDiscountsLoading) && (
                  <div className="p-4 bg-blue-50 rounded-lg border border-blue-200">
                    <div className="flex items-center gap-2 mb-2">
                      {automaticDiscountsLoading ? (
                        <Loader2 className="w-4 h-4 text-blue-600 animate-spin" />
                      ) : (
                        <Zap className="w-4 h-4 text-blue-600" />
                      )}
                      <Label className="text-sm font-medium text-blue-800">
                        Rabais Automatiques
                        {automaticDiscountsLoading && <span className="ml-2 text-blue-600">(calcul en cours...)</span>}
                      </Label>
                    </div>
                    {automaticDiscounts.length > 0 && (
                      <div className="space-y-1">
                        {automaticDiscounts.map((discount, idx) => (
                          <div key={idx} className="flex items-center justify-between text-sm">
                            <span className="text-blue-700">{discount.rule_name}</span>
                            <span className="font-medium text-blue-800">-{formatAmount(discount.discount_amount)}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {/* Sous-total et Total */}
                <div className="space-y-2">
                  {/* Toujours afficher le sous-total si le panier n'est pas vide */}
                  {cart.length > 0 && (
                    <div className="flex justify-between items-center p-3 bg-slate-50 rounded-lg">
                      <span className="text-sm text-slate-600">Sous-total:</span>
                      <span className="text-sm text-slate-600">
                        {formatAmount(calculateSubtotal())}
                      </span>
                    </div>
                  )}
                  
                  {/* Détail des rabais */}
                  {calculateDiscountAmount() > 0 && (
                    <div className="p-3 bg-green-50 rounded-lg border border-green-200 space-y-1">
                      {calculateProductDiscounts() > 0 && (
                        <div className="flex justify-between items-center text-sm">
                          <span className="text-green-600">Rabais produits:</span>
                          <span className="text-green-700 font-medium">-{formatAmount(calculateProductDiscounts())}</span>
                        </div>
                      )}
                      {calculateAutomaticDiscountAmount() > 0 && (
                        <div className="flex justify-between items-center text-sm">
                          <span className="text-green-600">Rabais automatiques:</span>
                          <span className="text-green-700 font-medium">-{formatAmount(calculateAutomaticDiscountAmount())}</span>
                        </div>
                      )}
                      {promoCodeValidation?.discount_amount > 0 && (
                        <div className="flex justify-between items-center text-sm">
                          <span className="text-green-600">Code promo ({promoCode}):</span>
                          <span className="text-green-700 font-medium">-{formatAmount(promoCodeValidation.discount_amount)}</span>
                        </div>
                      )}
                      {calculateManualDiscountAmount() > 0 && (
                        <div className="flex justify-between items-center text-sm">
                          <span className="text-green-600">Rabais manuel:</span>
                          <span className="text-green-700 font-medium">-{formatAmount(calculateManualDiscountAmount())}</span>
                        </div>
                      )}
                      <div className="flex justify-between items-center text-sm pt-1 border-t border-green-200">
                        <span className="text-green-700 font-medium">Total rabais:</span>
                        <span className="text-green-800 font-bold">-{formatAmount(calculateDiscountAmount())}</span>
                      </div>
                    </div>
                  )}
                  
                  <div className="flex justify-between items-center p-4 bg-teal-50 rounded-lg">
                    <span className="text-lg font-semibold text-slate-900">Total:</span>
                    <span className="text-2xl font-bold text-teal-700" data-testid="cart-total">
                      {formatAmount(calculateTotal())}
                    </span>
                  </div>
                </div>

                <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-2 sm:gap-3">
                  <Button type="button" variant="outline" onClick={() => handleSaleDialogChange(false)} tabIndex={6} data-testid="cancel-sale-button">
                    Annuler
                  </Button>
                  <Button 
                    type="button"
                    variant="outline"
                    onClick={handlePutOnHold}
                    disabled={cart.length === 0 || createPendingSale.isPending}
                    className="border-amber-400 text-amber-600 hover:bg-amber-50"
                    data-testid="put-on-hold-button"
                    tabIndex={5}
                  >
                    {createPendingSale.isPending ? (
                      <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                    ) : (
                      <Pause className="w-4 h-4 mr-2" />
                    )}
                    Mettre en attente
                  </Button>
                  <Button 
                    type="submit" 
                    data-testid="sale-submit-button" 
                    className="bg-teal-700 hover:bg-teal-800"
                    disabled={cart.length === 0 || createSale.isPending}
                    tabIndex={4}
                  >
                    {createSale.isPending ? 'Enregistrement…' : 'Valider la vente'}
                  </Button>
                </div>
              </form>
            </DialogContent>
          </Dialog>
          </div>
        </div>

        {/* Search */}
        <div className="flex flex-col sm:flex-row gap-3">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 text-slate-400 w-5 h-5" strokeWidth={1.5} />
            <Input
              placeholder="Rechercher par N° vente, client, agent..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              data-testid="sales-search-input"
              className="pl-10"
              disabled={!isWithinScheduledHours}
            />
          </div>
          <div className="relative w-full sm:w-48">
            <Calendar className="absolute left-3 top-1/2 transform -translate-y-1/2 text-slate-400 w-4 h-4" strokeWidth={1.5} />
            <Input
              type="date"
              value={searchDate}
              onChange={(e) => setSearchDate(e.target.value)}
              className="pl-10"
              placeholder="Date"
              disabled={!isWithinScheduledHours}
            />
          </div>
          <select
            value={salesViewFilter}
            onChange={(e) => setSalesViewFilter(e.target.value)}
            disabled={!isWithinScheduledHours}
            data-testid="sales-status-filter"
            className="h-10 w-full sm:w-44 rounded-md border border-slate-200 bg-white px-3 text-sm text-slate-700 focus:outline-none focus:ring-2 focus:ring-teal-500"
          >
            <option value="all">Toutes les ventes</option>
            <option value="completed">Payées</option>
            <option value="credit">À crédit</option>
            <option value="partial">Partiellement payées</option>
            <option value="cancelled">Annulées</option>
          </select>
          {(searchQuery || searchDate || salesViewFilter !== 'all') && (
            <Button 
              variant="outline" 
              onClick={() => { setSearchQuery(''); setSearchDate(''); setSalesViewFilter('all'); }}
              className="whitespace-nowrap"
            >
              <X className="w-4 h-4 mr-1" />
              Effacer
            </Button>
          )}
        </div>

        {/* Message de restriction pour utilisateurs hors horaires */}
        {!isWithinScheduledHours && (
          <div className="p-6 bg-amber-50 rounded-xl border border-amber-200">
            <div className="flex items-start gap-4">
              <div className="p-2 bg-amber-100 rounded-lg">
                <Timer className="w-6 h-6 text-amber-600" />
              </div>
              <div>
                <h3 className="font-semibold text-amber-800">Accès restreint - Hors horaires de travail</h3>
                <p className="text-sm text-amber-700 mt-1">
                  {shiftEligibility?.reason || 'Vous ne pouvez pas accéder à l\'historique des ventes en dehors de vos horaires planifiés.'}
                </p>
                {shiftEligibility?.schedule && (
                  <p className="text-sm text-amber-600 mt-2">
                    <strong>Horaires prévus :</strong> {shiftEligibility.schedule.start_time} - {shiftEligibility.schedule.end_time}
                  </p>
                )}
                {shiftEligibility?.current_time && (
                  <p className="text-xs text-amber-500 mt-1">
                    Heure actuelle : {shiftEligibility.current_time}
                  </p>
                )}
              </div>
            </div>
          </div>
        )}

        {/* Sales List - Masqué si hors horaires */}
        {isWithinScheduledHours && (
        <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden">
          <div className="overflow-x-auto">
            <ResponsiveTable className="w-full">
              <thead className="bg-slate-50 border-b border-slate-200">
                <tr>
                  <th className="px-6 py-4 text-left text-sm font-semibold text-slate-900" style={{ fontFamily: 'Manrope, sans-serif' }}>
                    N° Vente
                  </th>
                  <th className="px-6 py-4 text-left text-sm font-semibold text-slate-900" style={{ fontFamily: 'Manrope, sans-serif' }}>
                    Date
                  </th>
                  <th className="px-6 py-4 text-left text-sm font-semibold text-slate-900" style={{ fontFamily: 'Manrope, sans-serif' }}>
                    Agent
                  </th>
                  <th className="px-6 py-4 text-left text-sm font-semibold text-slate-900" style={{ fontFamily: 'Manrope, sans-serif' }}>
                    Client
                  </th>
                  <th className="px-6 py-4 text-left text-sm font-semibold text-slate-900" style={{ fontFamily: 'Manrope, sans-serif' }}>
                    Articles
                  </th>
                  <th className="px-6 py-4 text-left text-sm font-semibold text-slate-900" style={{ fontFamily: 'Manrope, sans-serif' }}>
                    Paiement
                  </th>
                  <th className="px-6 py-4 text-right text-sm font-semibold text-slate-900" style={{ fontFamily: 'Manrope, sans-serif' }}>
                    Total
                  </th>
                  <th className="px-6 py-4 text-center text-sm font-semibold text-slate-900" style={{ fontFamily: 'Manrope, sans-serif' }}>
                    Actions
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {filteredSales.map((sale) => (
                  <tr 
                    key={sale.id} 
                    className={`hover:bg-slate-50 transition-colors ${sale._offline && !sale._synced ? 'bg-amber-50/50' : ''}`} 
                    data-testid={`sale-row-${sale.id}`}
                  >
                    <td className="px-6 py-4 text-sm">
                      <div className="flex items-center gap-2">
                        <span className="font-mono font-semibold text-teal-700 bg-teal-50 px-2 py-1 rounded">
                          {sale.sale_number || `VNT-${sale.id?.substring(0, 8).toUpperCase()}`}
                        </span>
                        {sale._offline && !sale._synced && (
                          <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-amber-100 text-amber-700 text-xs" title="En attente de synchronisation">
                            <CloudOff className="w-3 h-3" />
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-6 py-4 text-sm text-slate-600" style={{ fontFamily: 'Inter, sans-serif' }}>
                      {new Date(sale.created_at).toLocaleString('fr-FR')}
                    </td>
                    <td className="px-6 py-4 text-sm text-slate-900">
                      <span 
                        className={`inline-flex items-center px-2.5 py-1 rounded-full text-xs font-semibold ${getAgentBadgeStyles(sale.user_role)}`}
                        title={sale.user_name || 'Inconnu'}
                      >
                        {sale.employee_code || 'N/A'}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-sm text-slate-900">
                      {getCustomerName(sale.customer_id)}
                    </td>
                    <td className="px-6 py-4 text-sm text-slate-900">
                      {sale.items?.length || 0} article(s)
                    </td>
                    <td className="px-6 py-4 text-sm text-slate-600" style={{ fontFamily: 'Inter, sans-serif' }}>
                      {sale.is_split_payment && sale.split_payments ? (
                        <div className="space-y-1">
                          {sale.split_payments.map((sp, idx) => (
                            <div key={idx} className="flex items-center gap-2 text-xs">
                              {getPaymentIcon(sp.method)}
                              <span>{getPaymentLabel(sp.method)}</span>
                              <span className="text-slate-400">({formatAmount(sp.amount)})</span>
                            </div>
                          ))}
                          {(sale.discount_amount || sale.discount) > 0 && (
                            <div className="flex items-center gap-1.5 text-xs mt-1 pt-1 border-t border-slate-200">
                              <Tag className="w-3 h-3 text-green-600" />
                              <span className="text-green-600 font-medium">
                                Rabais: -{formatAmount(sale.discount_amount || sale.discount)}
                              </span>
                            </div>
                          )}
                        </div>
                      ) : (
                        <div className="space-y-1">
                          <div className="flex items-center gap-2">
                            {getPaymentIcon(sale.payment_method)}
                            {getPaymentLabel(sale.payment_method)}
                          </div>
                          {(sale.discount_amount || sale.discount) > 0 && (
                            <div className="flex items-center gap-1.5 text-xs">
                              <Tag className="w-3 h-3 text-green-600" />
                              <span className="text-green-600 font-medium">
                                Rabais: -{formatAmount(sale.discount_amount || sale.discount)}
                              </span>
                            </div>
                          )}
                          {sale.has_debt && sale.debt_amount > 0 && (
                            <div className="flex items-center gap-1.5 text-xs">
                              <span className="text-amber-600 bg-amber-50 px-1.5 py-0.5 rounded">
                                Dette: {formatAmount(sale.debt_amount)}
                              </span>
                            </div>
                          )}
                          {(sale.insurance_amount || 0) > 0 && (
                            <div className="flex items-center gap-1.5 text-xs">
                              <span className="text-teal-700 bg-teal-50 px-1.5 py-0.5 rounded inline-flex items-center gap-1" data-testid={`sale-insurance-badge-${sale.id}`}>
                                <ShieldCheck className="w-3 h-3" /> Assurance: {formatAmount(sale.insurance_amount)}
                              </span>
                            </div>
                          )}
                        </div>
                      )}
                    </td>
                    <td className="px-6 py-4 text-right font-medium text-teal-700" style={{ fontFamily: 'Manrope, sans-serif' }}>
                      {formatAmount(sale.total || 0)}
                    </td>
                    <td className="px-6 py-4">
                      <div className="flex items-center justify-center gap-2">
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => handleViewDetails(sale)}
                          data-testid={`view-sale-${sale.id}`}
                          title="Voir les détails"
                        >
                          <Eye className="w-4 h-4" strokeWidth={1.5} />
                        </Button>
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => handlePrintReceipt(sale, undefined, { duplicate: true })}
                          data-testid={`receipt-sale-${sale.id}`}
                          className="text-slate-700 hover:text-slate-900 hover:bg-slate-100"
                          title="Réimprimer le reçu de caisse (ticket)"
                        >
                          <Printer className="w-4 h-4" strokeWidth={1.5} />
                        </Button>
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => generateSalePDF(sale)}
                          data-testid={`pdf-sale-${sale.id}`}
                          className="text-teal-600 hover:text-teal-700 hover:bg-teal-50"
                          title="Télécharger le reçu PDF"
                        >
                          <FileText className="w-4 h-4" strokeWidth={1.5} />
                        </Button>
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => handleReturnClick(sale)}
                          data-testid={`return-sale-${sale.id}`}
                          className="text-amber-600 hover:text-amber-700 hover:bg-amber-50"
                          title="Retour d'articles"
                        >
                          <RotateCcw className="w-4 h-4" strokeWidth={1.5} />
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </ResponsiveTable>
          </div>
          
          {/* Indicateur de chargement infini et compteur */}
          <div className="px-4 py-3 bg-slate-50 border-t border-slate-200 rounded-b-xl">
            <div className="flex items-center justify-between">
              <div className="text-sm text-slate-600">
                {sales.length} sur {totalSales} vente{totalSales > 1 ? 's' : ''} affichée{sales.length > 1 ? 's' : ''}
              </div>
              
              {/* Bouton charger plus ou indicateur */}
              <div className="flex items-center gap-2">
                {isFetchingNextPage && (
                  <div className="flex items-center gap-2 text-sm text-teal-600">
                    <Loader2 className="w-4 h-4 animate-spin" />
                    <span>Chargement...</span>
                  </div>
                )}
                
                {hasNextPage && !isFetchingNextPage && (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => fetchNextPage()}
                    className="text-teal-700 border-teal-200 hover:bg-teal-50"
                  >
                    Charger plus
                  </Button>
                )}
                
                {/* Message fin de liste */}
                {!hasNextPage && sales.length > 0 && (
                  <div className="text-sm text-slate-400">
                    ✓ Fin de la liste
                  </div>
                )}
              </div>
            </div>
          </div>
          
          {/* Element invisible pour déclencher le chargement au scroll */}
          {hasNextPage && <div ref={loadMoreRef} className="h-10 w-full" />}
          
          {filteredSales.length === 0 && (
            <div className="text-center py-12">
              <ShoppingCart className="w-12 h-12 text-slate-300 mx-auto mb-3" strokeWidth={1.5} />
              <p className="text-slate-500" style={{ fontFamily: 'Inter, sans-serif' }}>
                {searchQuery ? 'Aucune vente trouvée' : 'Aucune vente enregistrée'}
              </p>
            </div>
          )}
        </div>
        )}
      </div>

      {/* Dialog Détails de la vente */}
      <SaleDetailDialog
        open={showDetailDialog}
        onOpenChange={setShowDetailDialog}
        selectedSale={selectedSale}
        getCustomerName={getCustomerName}
        getPaymentIcon={getPaymentIcon}
        getPaymentLabel={getPaymentLabel}
        formatAmount={formatAmount}
        handlePrintReceipt={handlePrintReceipt}
        generateSalePDF={generateSalePDF}
      />

      {/* Dialog Retour d'articles */}
      <ReturnDialog
        open={showReturnDialog}
        onOpenChange={setShowReturnDialog}
        selectedSale={selectedSale}
        returnItems={returnItems}
        formatAmount={formatAmount}
        updateReturnQuantity={updateReturnQuantity}
        returnReason={returnReason}
        setReturnReason={setReturnReason}
        returnSplit={returnSplit}
        calculateRefundTotal={calculateRefundTotal}
        handleReturnSubmit={handleReturnSubmit}
        createReturn={createReturn}
      />

      {/* Dialog Historique des opérations */}
      <OperationsHistoryDialog
        open={showHistoryDialog}
        onOpenChange={setShowHistoryDialog}
        totalOperations={totalOperations}
        historyFilter={historyFilter}
        setHistoryFilter={setHistoryFilter}
        operationsHistory={operationsHistory}
        historyScrollRef={historyScrollRef}
        historyHasNext={historyHasNext}
        historyFetchingNext={historyFetchingNext}
        fetchNextHistoryPage={fetchNextHistoryPage}
        historyLoading={historyLoading}
        getAgentBadgeStyles={getAgentBadgeStyles}
        formatAmount={formatAmount}
        setSelectedReturnDetail={setSelectedReturnDetail}
        setShowReturnDetailDialog={setShowReturnDetailDialog}
      />

      {/* Dialog Détails du retour */}
      <ReturnDetailDialog
        open={showReturnDetailDialog}
        onOpenChange={setShowReturnDetailDialog}
        selectedReturnDetail={selectedReturnDetail}
        formatAmount={formatAmount}
      />

      {/* Dialog Ventes en attente */}
      <PendingSalesDialog
        open={showPendingSalesDialog}
        onOpenChange={setShowPendingSalesDialog}
        pendingSalesCount={pendingSalesCount}
        pendingSalesLoading={pendingSalesLoading}
        pendingSales={pendingSales}
        formatTimeRemaining={formatTimeRemaining}
        formatAmount={formatAmount}
        handleCancelPendingSale={handleCancelPendingSale}
        cancelPendingSale={cancelPendingSale}
        handleResumePendingSale={handleResumePendingSale}
      />

      {/* Popup impression du reçu après vente */}
      <ReceiptPromptDialog sale={receiptSale} onPrint={(cash) => handlePrintReceipt(receiptSale, cash)} onClose={() => setReceiptSale(null)} formatAmount={formatAmount} />

      {/* Barcode Scanner */}
      {showBarcodeScanner && (
        <BarcodeScanner
          onScan={handleBarcodeScan}
          onClose={() => setShowBarcodeScanner(false)}
        />
      )}
    </Layout>
  );
};

export default Sales;
