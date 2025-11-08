import os
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from database import init_db, get_db
from models import Produit, Fournisseur, Chantier, ProduitFournisseur
from utils import PrixComparator, FournisseurComparator
from sqlalchemy.orm import Session, load_only
from datetime import datetime
import json
import time

load_dotenv()  # Charger les variables d'environnement

# Modifier la configuration Flask
app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'dev-key-change-in-production')

init_db()

def get_db_session():
    """Générateur de session BD avec gestion propre du contexte"""
    db = next(get_db())
    try:
        yield db
    finally:
        db.close()

@app.route('/')
def index():
    db = next(get_db_session())
    try:
        # Récupérer les statistiques réelles
        stats = {
            'produits': db.query(Produit).count(),
            'fournisseurs': db.query(Fournisseur).count(),
            'chantiers': db.query(Chantier).count(),
            'chantiers_localises': db.query(Chantier).filter(
                Chantier.latitude.isnot(None), 
                Chantier.longitude.isnot(None)
            ).count(),
            'offres': db.query(ProduitFournisseur).count()
        }
        
        # Derniers produits
        derniers_produits = db.query(Produit).order_by(Produit.id.desc()).limit(5).all()
        
        # Chantiers actifs
        chantiers_actifs = db.query(Chantier).filter(
            Chantier.date_fin.is_(None) | (Chantier.date_fin > datetime.now())
        ).limit(5).all()
        
        # Offres récentes
        offres_recentes = db.query(ProduitFournisseur).join(Produit).join(Fournisseur)\
            .order_by(ProduitFournisseur.id.desc()).limit(5).all()
        
        # Produits populaires
        from sqlalchemy import func
        produits_populaires = db.query(
            Produit, 
            func.count(ProduitFournisseur.id).label('nb_offres')
        ).join(ProduitFournisseur)\
         .group_by(Produit.id)\
         .order_by(func.count(ProduitFournisseur.id).desc())\
         .limit(5).all()
        
        # Chantiers non localisés
        chantiers_non_localises = db.query(Chantier).filter(
            Chantier.latitude.is_(None) | Chantier.longitude.is_(None)
        ).limit(5).all()
        
        return render_template('index.html', 
                             stats=stats, 
                             derniers_produits=derniers_produits, 
                             chantiers_actifs=chantiers_actifs,
                             offres_recentes=offres_recentes,
                             produits_populaires=produits_populaires,
                             chantiers_non_localises=chantiers_non_localises)
    
    except Exception as e:
        print(f"Erreur: {e}")
        # Valeurs par défaut en cas d'erreur
        stats_defaut = {
            'chantiers': 0,
            'chantiers_localises': 0,
            'produits': 0,
            'fournisseurs': 0,
            'offres': 0
        }
        return render_template('index.html', 
                             stats=stats_defaut, 
                             derniers_produits=[], 
                             chantiers_actifs=[],
                             offres_recentes=[],
                             produits_populaires=[],
                             chantiers_non_localises=[])
    
    finally:
        db.close()

@app.route('/produits')
def gerer_produits():
    db = next(get_db_session())
    try:
        produits = db.query(Produit).all()
        return render_template('produits.html', produits=produits)
    except Exception as e:
        flash(f'Erreur lors du chargement des produits: {str(e)}', 'error')
        return render_template('produits.html', produits=[])
    finally:
        db.close()

@app.route('/ajouter_produit', methods=['POST'])
def ajouter_produit():
    nom = request.form.get('nom', '').strip()
    categorie = request.form.get('categorie', '').strip()
    unite = request.form.get('unite', '').strip()
    description = request.form.get('description', '').strip()
    
    if not nom:
        flash('Le nom du produit est obligatoire', 'error')
        return redirect(url_for('gerer_produits'))
    
    db = next(get_db_session())
    try:
        # Vérifier si le produit existe déjà
        existing = db.query(Produit).filter(Produit.nom == nom).first()
        if existing:
            flash('Un produit avec ce nom existe déjà', 'error')
            return redirect(url_for('gerer_produits'))
            
        produit = Produit(nom=nom, categorie=categorie, unite=unite, description=description)
        db.add(produit)
        db.commit()
        flash('Produit ajouté avec succès!', 'success')
    except Exception as e:
        db.rollback()
        flash(f'Erreur lors de l\'ajout: {str(e)}', 'error')
    finally:
        db.close()
    
    return redirect(url_for('gerer_produits'))

@app.route('/modifier_produit', methods=['POST'])
def modifier_produit():
    produit_id = request.form.get('produit_id')
    nom = request.form.get('nom', '').strip()
    categorie = request.form.get('categorie', '').strip()
    unite = request.form.get('unite', '').strip()
    description = request.form.get('description', '').strip()
    
    if not produit_id or not nom:
        flash('ID produit et nom sont obligatoires', 'error')
        return redirect(url_for('gerer_produits'))
    
    db = next(get_db_session())
    try:
        produit = db.query(Produit).filter(Produit.id == produit_id).first()
        if produit:
            # Vérifier si un autre produit a déjà ce nom
            existing = db.query(Produit).filter(
                Produit.nom == nom, 
                Produit.id != produit_id
            ).first()
            if existing:
                flash('Un autre produit avec ce nom existe déjà', 'error')
                return redirect(url_for('gerer_produits'))
                
            produit.nom = nom
            produit.categorie = categorie
            produit.unite = unite
            produit.description = description
            db.commit()
            flash('Produit modifié avec succès!', 'success')
        else:
            flash('Produit non trouvé', 'error')
    except Exception as e:
        db.rollback()
        flash(f'Erreur lors de la modification: {str(e)}', 'error')
    finally:
        db.close()
    
    return redirect(url_for('gerer_produits'))

@app.route('/get_produit/<int:produit_id>')
def get_produit(produit_id):
    db = next(get_db_session())
    try:
        produit = db.query(Produit).filter(Produit.id == produit_id).first()
        if produit:
            return jsonify({
                'id': produit.id,
                'nom': produit.nom,
                'categorie': produit.categorie,
                'unite': produit.unite,
                'description': produit.description
            })
        else:
            return jsonify({'error': 'Produit non trouvé'}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        db.close()

@app.route('/supprimer_produit', methods=['POST'])
def supprimer_produit():
    produit_id = request.form.get('id')
    
    if not produit_id:
        flash('ID du produit manquant', 'error')
        return redirect(url_for('gerer_produits'))
    
    db = next(get_db_session())
    try:
        produit = db.query(Produit).filter(Produit.id == produit_id).first()
        if produit:
            # Supprimer d'abord les offres associées
            db.query(ProduitFournisseur).filter(ProduitFournisseur.produit_id == produit_id).delete()
            # Puis supprimer le produit
            db.delete(produit)
            db.commit()
            flash('Produit supprimé avec succès!', 'success')
        else:
            flash('Produit non trouvé', 'error')
    except Exception as e:
        db.rollback()
        flash(f'Erreur lors de la suppression: {str(e)}', 'error')
    finally:
        db.close()
    
    return redirect(url_for('gerer_produits'))

@app.route('/fournisseurs')
def gerer_fournisseurs():
    db = next(get_db_session())
    try:
        fournisseurs = db.query(Fournisseur).all()
        return render_template('fournisseurs.html', fournisseurs=fournisseurs)
    except Exception as e:
        flash(f'Erreur lors du chargement des fournisseurs: {str(e)}', 'error')
        return render_template('fournisseurs.html', fournisseurs=[])
    finally:
        db.close()

@app.route('/ajouter_fournisseur', methods=['POST'])
def ajouter_fournisseur():
    nom = request.form.get('nom', '').strip()
    adresse = request.form.get('adresse', '').strip()
    telephone = request.form.get('telephone', '').strip()
    email = request.form.get('email', '').strip()
    
    if not nom or not adresse:
        flash('Le nom et l\'adresse sont obligatoires', 'error')
        return redirect(url_for('gerer_fournisseurs'))
    
    db = next(get_db_session())
    try:
        # Vérifier si le fournisseur existe déjà
        existing = db.query(Fournisseur).filter(Fournisseur.nom == nom).first()
        if existing:
            flash('Un fournisseur avec ce nom existe déjà', 'error')
            return redirect(url_for('gerer_fournisseurs'))
            
        fournisseur = Fournisseur(nom=nom, adresse=adresse, telephone=telephone, email=email)
        db.add(fournisseur)
        db.commit()
        flash('Fournisseur ajouté avec succès!', 'success')
    except Exception as e:
        db.rollback()
        flash(f'Erreur lors de l\'ajout: {str(e)}', 'error')
    finally:
        db.close()
    
    return redirect(url_for('gerer_fournisseurs'))

@app.route('/modifier_fournisseur', methods=['POST'])
def modifier_fournisseur():
    fournisseur_id = request.form.get('fournisseur_id')
    nom = request.form.get('nom', '').strip()
    adresse = request.form.get('adresse', '').strip()
    telephone = request.form.get('telephone', '').strip()
    email = request.form.get('email', '').strip()
    
    if not fournisseur_id or not nom or not adresse:
        flash('ID, nom et adresse sont obligatoires', 'error')
        return redirect(url_for('gerer_fournisseurs'))
    
    db = next(get_db_session())
    try:
        fournisseur = db.query(Fournisseur).filter(Fournisseur.id == fournisseur_id).first()
        if fournisseur:
            # Vérifier si un autre fournisseur a déjà ce nom
            existing = db.query(Fournisseur).filter(
                Fournisseur.nom == nom, 
                Fournisseur.id != fournisseur_id
            ).first()
            if existing:
                flash('Un autre fournisseur avec ce nom existe déjà', 'error')
                return redirect(url_for('gerer_fournisseurs'))
                
            fournisseur.nom = nom
            fournisseur.adresse = adresse
            fournisseur.telephone = telephone
            fournisseur.email = email
            db.commit()
            flash('Fournisseur modifié avec succès!', 'success')
        else:
            flash('Fournisseur non trouvé', 'error')
    except Exception as e:
        db.rollback()
        flash(f'Erreur lors de la modification: {str(e)}', 'error')
    finally:
        db.close()
    
    return redirect(url_for('gerer_fournisseurs'))

@app.route('/get_fournisseur/<int:fournisseur_id>')
def get_fournisseur(fournisseur_id):
    db = next(get_db_session())
    try:
        fournisseur = db.query(Fournisseur).filter(Fournisseur.id == fournisseur_id).first()
        if fournisseur:
            return jsonify({
                'id': fournisseur.id,
                'nom': fournisseur.nom,
                'adresse': fournisseur.adresse,
                'telephone': fournisseur.telephone,
                'email': fournisseur.email
            })
        else:
            return jsonify({'error': 'Fournisseur non trouvé'}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        db.close()

@app.route('/supprimer_fournisseur', methods=['POST'])
def supprimer_fournisseur():
    fournisseur_id = request.form.get('id')
    
    if not fournisseur_id:
        flash('ID du fournisseur manquant', 'error')
        return redirect(url_for('gerer_fournisseurs'))
    
    db = next(get_db_session())
    try:
        fournisseur = db.query(Fournisseur).filter(Fournisseur.id == fournisseur_id).first()
        if fournisseur:
            # Supprimer d'abord les offres associées
            db.query(ProduitFournisseur).filter(ProduitFournisseur.fournisseur_id == fournisseur_id).delete()
            # Puis supprimer le fournisseur
            db.delete(fournisseur)
            db.commit()
            flash('Fournisseur supprimé avec succès!', 'success')
        else:
            flash('Fournisseur non trouvé', 'error')
    except Exception as e:
        db.rollback()
        flash(f'Erreur lors de la suppression: {str(e)}', 'error')
    finally:
        db.close()
    
    return redirect(url_for('gerer_fournisseurs'))

@app.route('/chantiers')
def gerer_chantiers():
    """Page principale de gestion des chantiers"""
    db = next(get_db_session())
    try:
        chantiers = db.query(Chantier).order_by(Chantier.date_debut.desc()).all()
        return render_template('chantiers.html', chantiers=chantiers)
    except Exception as e:
        flash(f'Erreur lors du chargement des chantiers: {str(e)}', 'error')
        return render_template('chantiers.html', chantiers=[])
    finally:
        db.close()

@app.route('/ajouter_chantier', methods=['POST'])
def ajouter_chantier():
    nom = request.form.get('nom', '').strip()
    adresse = request.form.get('adresse', '').strip()
    date_debut = request.form.get('date_debut', '').strip()
    date_fin = request.form.get('date_fin', '').strip()
    latitude = request.form.get('latitude', '').strip()
    longitude = request.form.get('longitude', '').strip()
    
    if not nom or not adresse:
        flash('Le nom et l\'adresse sont obligatoires', 'error')
        return redirect(url_for('gerer_chantiers'))
    
    db = next(get_db_session())
    try:
        # Vérifier si le chantier existe déjà
        existing = db.query(Chantier).filter(Chantier.nom == nom).first()
        if existing:
            flash('Un chantier avec ce nom existe déjà', 'error')
            return redirect(url_for('gerer_chantiers'))
        
        # Conversion des dates
        date_debut_obj = datetime.strptime(date_debut, '%Y-%m-%d').date() if date_debut else None
        date_fin_obj = datetime.strptime(date_fin, '%Y-%m-%d').date() if date_fin else None
        
        # Conversion des coordonnées
        lat = float(latitude) if latitude else None
        lon = float(longitude) if longitude else None
            
        chantier = Chantier(
            nom=nom, 
            adresse=adresse, 
            date_debut=date_debut_obj, 
            date_fin=date_fin_obj,
            latitude=lat,
            longitude=lon
        )
        db.add(chantier)
        db.commit()
        flash('Chantier ajouté avec succès!', 'success')
    except Exception as e:
        db.rollback()
        flash(f'Erreur lors de l\'ajout: {str(e)}', 'error')
    finally:
        db.close()
    
    return redirect(url_for('gerer_chantiers'))

@app.route('/modifier_chantier', methods=['POST'])
def modifier_chantier():
    chantier_id = request.form.get('chantier_id')
    nom = request.form.get('nom', '').strip()
    adresse = request.form.get('adresse', '').strip()
    date_debut = request.form.get('date_debut', '').strip()
    date_fin = request.form.get('date_fin', '').strip()
    latitude = request.form.get('latitude', '').strip()
    longitude = request.form.get('longitude', '').strip()
    
    if not chantier_id or not nom or not adresse:
        flash('ID, nom et adresse sont obligatoires', 'error')
        return redirect(url_for('gerer_chantiers'))
    
    db = next(get_db_session())
    try:
        chantier = db.query(Chantier).filter(Chantier.id == chantier_id).first()
        if chantier:
            # Vérifier si un autre chantier a déjà ce nom
            existing = db.query(Chantier).filter(
                Chantier.nom == nom, 
                Chantier.id != chantier_id
            ).first()
            if existing:
                flash('Un autre chantier avec ce nom existe déjà', 'error')
                return redirect(url_for('gerer_chantiers'))
            
            # Conversion des dates
            date_debut_obj = datetime.strptime(date_debut, '%Y-%m-%d').date() if date_debut else None
            date_fin_obj = datetime.strptime(date_fin, '%Y-%m-%d').date() if date_fin else None
            
            # Conversion des coordonnées
            lat = float(latitude) if latitude else None
            lon = float(longitude) if longitude else None
                
            chantier.nom = nom
            chantier.adresse = adresse
            chantier.date_debut = date_debut_obj
            chantier.date_fin = date_fin_obj
            chantier.latitude = lat
            chantier.longitude = lon
            db.commit()
            flash('Chantier modifié avec succès!', 'success')
        else:
            flash('Chantier non trouvé', 'error')
    except Exception as e:
        db.rollback()
        flash(f'Erreur lors de la modification: {str(e)}', 'error')
    finally:
        db.close()
    
    return redirect(url_for('gerer_chantiers'))

@app.route('/get_chantier/<int:chantier_id>')
def get_chantier(chantier_id):
    """Récupérer les données d'un chantier - Version optimisée"""
    start_time = time.time()
    db = next(get_db_session())
    
    try:
        chantier = db.query(Chantier).filter(Chantier.id == chantier_id).first()
        
        if not chantier:
            return jsonify({'error': 'Chantier non trouvé'}), 404
        
        response_data = {
            'id': chantier.id,
            'nom': chantier.nom,
            'adresse': chantier.adresse,
            'date_debut': chantier.date_debut.strftime('%Y-%m-%d') if chantier.date_debut else None,
            'date_fin': chantier.date_fin.strftime('%Y-%m-%d') if chantier.date_fin else None,
            'latitude': chantier.latitude,
            'longitude': chantier.longitude
        }
        
        print(f"Temps get_chantier: {time.time() - start_time:.3f}s")
        return jsonify(response_data)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        db.close()

@app.route('/supprimer_chantier/<int:chantier_id>', methods=['DELETE'])
def supprimer_chantier(chantier_id):
    db = next(get_db_session())
    try:
        chantier = db.query(Chantier).filter(Chantier.id == chantier_id).first()
        if chantier:
            db.delete(chantier)
            db.commit()
            return jsonify({'success': True, 'message': 'Chantier supprimé avec succès!'})
        else:
            return jsonify({'success': False, 'message': 'Chantier non trouvé'}), 404
    except Exception as e:
        db.rollback()
        return jsonify({'success': False, 'message': f'Erreur lors de la suppression: {str(e)}'}), 500
    finally:
        db.close()

@app.route('/geolocaliser_chantier/<int:chantier_id>', methods=['POST'])
def geolocaliser_chantier(chantier_id):
    """Géolocaliser un chantier via API"""
    db = next(get_db_session())
    try:
        data = request.get_json()
        chantier = db.query(Chantier).filter(Chantier.id == chantier_id).first()
        if not chantier:
            return jsonify({'success': False, 'message': 'Chantier non trouvé'}), 404
        
        # Utiliser les coordonnées fournies dans la requête
        latitude = data.get('latitude')
        longitude = data.get('longitude')
        
        if latitude and longitude:
            chantier.latitude = float(latitude)
            chantier.longitude = float(longitude)
            db.commit()
            return jsonify({
                'success': True,
                'message': 'Coordonnées GPS mises à jour',
                'latitude': latitude,
                'longitude': longitude
            })
        else:
            return jsonify({
                'success': False,
                'message': 'Coordonnées manquantes dans la requête'
            }), 400
            
    except Exception as e:
        db.rollback()
        return jsonify({'success': False, 'message': f'Erreur: {str(e)}'}), 500
    finally:
        db.close()

@app.route('/comparaison')
def comparaison():
    db = next(get_db_session())
    try:
        produits = db.query(Produit).all()
        chantiers = db.query(Chantier).all()
        fournisseurs = db.query(Fournisseur).all()
        return render_template('comparaison.html', produits=produits, chantiers=chantiers, fournisseurs=fournisseurs)
    except Exception as e:
        flash(f'Erreur lors du chargement: {str(e)}', 'error')
        return render_template('comparaison.html', produits=[], chantiers=[], fournisseurs=[])
    finally:
        db.close()

@app.route('/comparer_prix')
def comparer_prix():
    produit_id = request.args.get('produit_id')
    
    if not produit_id:
        return jsonify({'error': 'ID produit manquant'}), 400
    
    try:
        db = next(get_db_session())
        offres = PrixComparator.comparer_prix(int(produit_id), db)
        resultats = []
        
        for offre in offres:
            resultats.append({
                'fournisseur': offre.fournisseur.nom,
                'prix': offre.prix,
                'delai': offre.delai_livraison,
                'telephone': offre.fournisseur.telephone,
                'email': offre.fournisseur.email
            })
        
        return jsonify(resultats)
    except ValueError:
        return jsonify({'error': 'ID produit invalide'}), 400
    except Exception as e:
        return jsonify({'error': f'Erreur lors de la comparaison: {str(e)}'}), 500
    finally:
        db.close()

@app.route('/trouver_fournisseur_proche')
def trouver_fournisseur_proche():
    chantier_id = request.args.get('chantier_id')
    produit_id = request.args.get('produit_id')
    
    if not chantier_id or not produit_id:
        return jsonify({'error': 'ID chantier ou produit manquant'}), 400
    
    try:
        db = next(get_db_session())
        comparator = FournisseurComparator()
        resultat = comparator.trouver_fournisseur_proche(int(chantier_id), int(produit_id), db)
        
        if resultat:
            offre, distance = resultat
            return jsonify({
                'fournisseur': offre.fournisseur.nom,
                'prix': offre.prix,
                'distance': round(distance, 2),
                'adresse': offre.fournisseur.adresse,
                'telephone': offre.fournisseur.telephone,
                'email': offre.fournisseur.email
            })
        
        return jsonify({'error': 'Aucun fournisseur trouvé pour ce produit'})
    except ValueError:
        return jsonify({'error': 'ID chantier ou produit invalide'}), 400
    except Exception as e:
        return jsonify({'error': f'Erreur lors de la recherche: {str(e)}'}), 500
    finally:
        db.close()

@app.route('/ajouter_offre_prix', methods=['POST'])
def ajouter_offre_prix():
    produit_id = request.form.get('produit_id')
    fournisseur_id = request.form.get('fournisseur_id')
    prix = request.form.get('prix')
    delai_livraison = request.form.get('delai_livraison')
    
    # Validation des données
    if not all([produit_id, fournisseur_id, prix, delai_livraison]):
        flash('Tous les champs sont obligatoires', 'error')
        return redirect(url_for('comparaison'))
    
    try:
        prix = float(prix)
        delai_livraison = int(delai_livraison)
        
        if prix <= 0:
            flash('Le prix doit être positif', 'error')
            return redirect(url_for('comparaison'))
            
        if delai_livraison < 0:
            flash('Le délai de livraison ne peut pas être négatif', 'error')
            return redirect(url_for('comparaison'))
            
    except ValueError:
        flash('Prix ou délai de livraison invalide', 'error')
        return redirect(url_for('comparaison'))
    
    db = next(get_db_session())
    try:
        # Vérifier si l'offre existe déjà
        existing = db.query(ProduitFournisseur).filter(
            ProduitFournisseur.produit_id == produit_id,
            ProduitFournisseur.fournisseur_id == fournisseur_id
        ).first()
        
        if existing:
            flash('Une offre existe déjà pour ce produit et ce fournisseur', 'error')
            return redirect(url_for('comparaison'))
            
        offre = ProduitFournisseur(
            produit_id=produit_id,
            fournisseur_id=fournisseur_id,
            prix=prix,
            delai_livraison=delai_livraison
        )
        db.add(offre)
        db.commit()
        flash('Offre de prix ajoutée avec succès!', 'success')
    except Exception as e:
        db.rollback()
        flash(f'Erreur lors de l\'ajout: {str(e)}', 'error')
    finally:
        db.close()
    
    return redirect(url_for('comparaison'))

@app.route('/api/geolocaliser_fournisseur/<int:fournisseur_id>', methods=['POST'])
def geolocaliser_fournisseur(fournisseur_id):
    """API pour géolocaliser un fournisseur"""
    db = next(get_db_session())
    try:
        fournisseur = db.query(Fournisseur).filter(Fournisseur.id == fournisseur_id).first()
        if not fournisseur:
            return jsonify({'error': 'Fournisseur non trouvé'}), 404
        
        from utils import DistanceCalculator
        calculator = DistanceCalculator()
        lat, lon = calculator.get_coordinates(fournisseur.adresse)
        
        if lat and lon:
            fournisseur.latitude = lat
            fournisseur.longitude = lon
            db.commit()
            return jsonify({
                'success': True,
                'latitude': lat,
                'longitude': lon
            })
        else:
            return jsonify({'error': 'Impossible de géolocaliser cette adresse'}), 400
            
    except Exception as e:
        db.rollback()
        return jsonify({'error': f'Erreur: {str(e)}'}), 500
    finally:
        db.close()

@app.errorhandler(404)
def not_found(error):
    return render_template('404.html'), 404

@app.errorhandler(500)
def internal_error(error):
    return render_template('500.html'), 500

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_DEBUG', 'False').lower() == 'true'
    app.run(host='0.0.0.0', port=port, debug=debug)