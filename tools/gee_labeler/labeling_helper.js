/**
 * =====================================================================
 * Hidden Heat: Module 1 Step 0 – NAIP 2022 Blind Hand-Labeling Helper
 * =====================================================================
 * 
 * Purpose:
 *   Interactive Google Earth Engine Code Editor (JavaScript) application
 *   for blind visual labeling of 260 stratified candidate points over 
 *   high-resolution (~0.6 m) NAIP 2022 imagery.
 * 
 * Strict Blind Protocol:
 *   - Zero CDL or DWR layers are loaded in this script.
 *   - Points are presented in a seeded pseudo-random shuffle (seed 42)
 *     so sequence order has zero correlation with CDL candidate strata.
 *   - point_id is completely hidden in the UI; only 'Point N of 260' is shown.
 *   - Candidate points are rendered as small neutral markers.
 *   - Current active point is highlighted with automatic zoom (level ~18).
 *   - The labeler evaluates the 10 m pixel centered on the crosshair.
 * 
 * Cumulative Multi-Batch Persistence & Resume:
 *   - Earth Engine refuses to overwrite existing asset IDs in Export tasks.
 *   - Each export is cumulative (contains all labels up to that point) and
 *     written to numbered batch assets: naip_labels_2022_b01, b02, b03...
 *   - On startup, the script lists assets using ee.data.listAssets(ASSET_FOLDER, {}, ...),
 *     identifies the highest-numbered batch, loads it as the single authoritative set,
 *     restores labels and coordinates (with geometry fallback), and auto-resumes at the
 *     first unlabeled point.
 *   - In-panel milestone notices appear every 50 labels (no blocking alerts).
 * 
 * How to run:
 *   1. Open https://code.earthengine.google.com/ in your browser.
 *   2. Create a new script, paste this entire file, and click 'Run'.
 *   3. Label points using the sidebar buttons [Strawberry], [Other Crop], [Non-Crop], [Unsure].
 *   4. Click 'Save & Export Batch' to trigger the Task in the Code Editor 'Tasks' tab.
 * =====================================================================
 */

// ===== SECTION 1: User Parameters (edit these for a new region or year) =====

var GEE_PROJECT_ID = '<YOUR_GEE_PROJECT_ID>';                         // Supply your own GEE Cloud project ID
var AOI            = ee.Geometry.BBox(-121.90, 36.55, -121.50, 37.00); // Study area bounding box (WGS84)
var YEAR           = 2022;                                             // NAIP imagery year
var EXPORT_NAME    = 'naip_labels_' + YEAR;                            // Prefix for cumulative batch assets (_b01, _b02, ...)
var CLASSES        = [
  {key: 'strawberry', code:  1, color: '#D32F2F', button: '1. Strawberry (Plastic beds / berry canopy)'},
  {key: 'other_crop', code:  2, color: '#388E3C', button: '2. Other Crop (Vegetables / vines / tree fruit)'},
  {key: 'non_crop',   code:  0, color: '#1976D2', button: '3. Non-Crop (Urban / road / bare / natural veg)'},
  {key: 'unsure',     code: -1, color: '#757575', button: '4. Unsure (Mixed pixel / parcel edge / ambiguous)'}
];

// Derived Earth Engine asset paths (no personal IDs hard-coded)
var ASSET_FOLDER        = 'projects/' + GEE_PROJECT_ID + '/assets/hidden_heat';
var CANDIDATE_ASSET_ID  = ASSET_FOLDER + '/m1_candidates_' + YEAR;
var LABELS_ASSET_PREFIX = ASSET_FOLDER + '/' + EXPORT_NAME;
var BBOX                = AOI;

// Load NAIP collection for YEAR
var naipCollection = ee.ImageCollection('USDA/NAIP/DOQQ')
  .filterBounds(AOI)
  .filterDate(YEAR + '-01-01', (YEAR + 1) + '-01-01');

var naipRgb = naipCollection.select(['R', 'G', 'B']).mosaic();
var naipCir = naipCollection.select(['N', 'R', 'G']).mosaic();

// Load pre-generated candidate points (blind: point_id, block_id, lon, lat only)
var candidatesFc = ee.FeatureCollection(CANDIDATE_ASSET_ID);

// Visualization palettes
var visRgb = {min: 0, max: 255};
var visCir = {min: 0, max: 255};


// ===== SECTION 2: Map Setup & Layers =====

Map.clear();
Map.setOptions('HYBRID');
Map.centerObject(AOI, 11);

// Add base imagery layers
Map.addLayer(naipCir, visCir, 'NAIP ' + YEAR + ' False Color (CIR: N-R-G)', false);
Map.addLayer(naipRgb, visRgb, 'NAIP ' + YEAR + ' True Color (R-G-B)', true);

// Add candidate points as neutral small white circles
var candidatesVis = candidatesFc.style({
  color: 'FFFFFF',
  pointSize: 4,
  fillColor: 'FFFFFF88',
  width: 1
});
Map.addLayer(candidatesVis, {}, 'All Candidate Points (Neutral)', true);

// Create image layer for highlighting current target point with explicit min, max, palette
var highlightLayer = ui.Map.Layer(
  ee.Image().byte(),
  {min: 1, max: 2, palette: ['#FF0055', '#FFFF00']},
  'Current Target Point'
);
Map.layers().add(highlightLayer);


// ===== SECTION 3: Client-Side State Management =====

var state = {
  points: [],           // Seeded-shuffled array of {point_id, block_id, lon, lat}
  currentIndex: 0,      // Current index in points array
  labels: {},           // Map: point_id -> {class, class_code, notes, timestamp, lon, lat}
  counts: {
    strawberry: 0,
    other_crop: 0,
    non_crop: 0,
    unsure: 0
  },
  nextBatchNum: 1       // Next batch asset sequence number
};


// ===== SECTION 4: User Interface Construction =====

var sidebar = ui.Panel({
  layout: ui.Panel.Layout.flow('vertical'),
  style: {
    width: '380px',
    padding: '12px',
    border: '1px solid #CCCCCC',
    backgroundColor: '#FAFAFA'
  }
});

// Title & Instructions
sidebar.add(ui.Label({
  value: '🍓 Hidden Heat: NAIP 2022 Labeler',
  style: {fontSize: '18px', fontWeight: 'bold', color: '#B71C1C', margin: '0 0 4px 0'}
}));

sidebar.add(ui.Label({
  value: 'Blind validation labeling for Module 1. Evaluate the ~10 m pixel at the crosshair. Edge or mixed pixels should be marked Unsure.',
  style: {fontSize: '12px', color: '#555555', margin: '0 0 10px 0'}
}));

// In-Panel Milestone Notice Banner (replaces alert dialogs)
var pnlMilestone = ui.Panel({
  layout: ui.Panel.Layout.flow('vertical'),
  style: {
    backgroundColor: '#FFF9C4',
    border: '1px solid #FBC02D',
    padding: '8px',
    margin: '0 0 10px 0',
    shown: false
  }
});
var lblMilestoneText = ui.Label({
  value: '',
  style: {fontSize: '12px', fontWeight: 'bold', color: '#E65100'}
});
pnlMilestone.add(lblMilestoneText);
sidebar.add(pnlMilestone);

// Point Navigation Header (point_id strictly hidden for blindness)
var lblProgress = ui.Label({
  value: 'Loading candidate points...',
  style: {fontSize: '15px', fontWeight: 'bold', color: '#1A237E', margin: '4px 0'}
});
sidebar.add(lblProgress);

var lblMeta = ui.Label({
  value: 'Block ID: - | Coordinates: -',
  style: {fontSize: '11px', color: '#777777', margin: '0 0 8px 0'}
});
sidebar.add(lblMeta);

// Navigation Buttons (Prev / Next)
var pnlNav = ui.Panel({
  layout: ui.Panel.Layout.flow('horizontal'),
  style: {margin: '0 0 10px 0'}
});

var btnPrev = ui.Button({
  label: '⬅️ Previous Point',
  onClick: function() { navigatePoint(-1); },
  style: {stretch: 'horizontal'}
});

var btnNext = ui.Button({
  label: 'Next Point ➡️',
  onClick: function() { navigatePoint(1); },
  style: {stretch: 'horizontal'}
});

pnlNav.add(btnPrev);
pnlNav.add(btnNext);
sidebar.add(pnlNav);

// Labeling Buttons
sidebar.add(ui.Label({
  value: 'Assign Class:',
  style: {fontSize: '13px', fontWeight: 'bold', margin: '6px 0 4px 0'}
}));

function makeClassButton(label, color, className, classCode) {
  return ui.Button({
    label: label,
    onClick: function() { assignClass(className, classCode); },
    style: {
      stretch: 'horizontal',
      backgroundColor: color,
      color: '#FFFFFF',
      fontWeight: 'bold',
      margin: '3px 0'
    }
  });
}

CLASSES.forEach(function(cls) {
  sidebar.add(makeClassButton(cls.button, cls.color, cls.key, cls.code));
});

// Optional Notes Box
sidebar.add(ui.Label({
  value: 'Optional Notes for this Point:',
  style: {fontSize: '12px', fontWeight: 'bold', margin: '10px 0 2px 0'}
}));

var txtNotes = ui.Textbox({
  placeholder: 'e.g. raised beds clearly visible, or near farm road',
  style: {stretch: 'horizontal', margin: '0 0 10px 0'}
});
sidebar.add(txtNotes);

// Current Point Status
var lblCurrentStatus = ui.Label({
  value: 'Status: Unlabeled',
  style: {fontSize: '12px', fontStyle: 'italic', color: '#D32F2F', margin: '0 0 10px 0'}
});
sidebar.add(lblCurrentStatus);

// Statistics Dashboard
sidebar.add(ui.Label({
  value: 'Labeling Progress & Counts:',
  style: {fontSize: '13px', fontWeight: 'bold', margin: '8px 0 4px 0'}
}));

var pnlStats = ui.Panel({
  style: {backgroundColor: '#EEEEEE', padding: '8px', margin: '0 0 12px 0', border: '1px solid #E0E0E0'}
});
var lblStatTotal = ui.Label('Labeled: 0 / 260 (0%)', {fontSize: '12px', fontWeight: 'bold'});
var lblStatSB = ui.Label('🍓 Strawberry: 0', {fontSize: '11px', color: '#B71C1C'});
var lblStatOther = ui.Label('🥦 Other Crop: 0', {fontSize: '11px', color: '#1B5E20'});
var lblStatNon = ui.Label('🏠 Non-Crop: 0', {fontSize: '11px', color: '#0D47A1'});
var lblStatUnsure = ui.Label('❓ Unsure: 0', {fontSize: '11px', color: '#616161'});

pnlStats.add(lblStatTotal);
pnlStats.add(lblStatSB);
pnlStats.add(lblStatOther);
pnlStats.add(lblStatNon);
pnlStats.add(lblStatUnsure);
sidebar.add(pnlStats);

// Save & Export Button with Dynamic Batch Name
var btnExport = ui.Button({
  label: '💾 Save & Export Batch to Asset',
  onClick: function() { exportLabelsToAsset(); },
  style: {
    stretch: 'horizontal',
    backgroundColor: '#FFA000',
    color: '#000000',
    fontWeight: 'bold',
    margin: '8px 0'
  }
});
sidebar.add(btnExport);

var lblExportStatus = ui.Label({
  value: '',
  style: {fontSize: '11px', color: '#2E7D32', margin: '2px 0'}
});
sidebar.add(lblExportStatus);

ui.root.add(sidebar);


// ===== SECTION 5: Core Interactive Logic =====

function pad(num, size) {
  var s = '00' + num;
  return s.substr(s.length - size);
}

// Seeded deterministic Fisher-Yates shuffle (seed = 42)
function seededShuffle(arr, seed) {
  var s = seed;
  function rand() {
    s = (s * 9301 + 49297) % 233280;
    return s / 233280;
  }
  var array = arr.slice();
  for (var i = array.length - 1; i > 0; i--) {
    var j = Math.floor(rand() * (i + 1));
    var temp = array[i];
    array[i] = array[j];
    array[j] = temp;
  }
  return array;
}

function updateHighlight() {
  if (state.points.length === 0) return;
  var pt = state.points[state.currentIndex];
  var geom = ee.Geometry.Point([pt.lon, pt.lat]);
  
  // Paint target point: value 1 = outer ring (#FF0055), value 2 = center dot (#FFFF00)
  var ptImg = ee.Image().byte();
  var ring = geom.buffer(15).difference(geom.buffer(10));
  var dot = geom.buffer(4);
  var styled = ptImg.paint(ring, 1, 3).paint(dot, 2, 2);
  
  highlightLayer.setEeObject(styled);
  Map.centerObject(geom, 18);
  
  // Update Header (blind: point_id strictly hidden)
  lblProgress.setValue('Point ' + (state.currentIndex + 1) + ' of ' + state.points.length);
  lblMeta.setValue('Block ID: ' + pt.block_id + ' | Lon: ' + pt.lon.toFixed(5) + ', Lat: ' + pt.lat.toFixed(5));
  
  // Update status for this point
  if (state.labels[pt.point_id]) {
    var cur = state.labels[pt.point_id];
    lblCurrentStatus.setValue('Labeled as: ' + cur.class.toUpperCase() + (cur.notes ? ' (' + cur.notes + ')' : ''));
    lblCurrentStatus.style().set('color', '#2E7D32');
    txtNotes.setValue(cur.notes || '');
  } else {
    lblCurrentStatus.setValue('Status: Unlabeled');
    lblCurrentStatus.style().set('color', '#D32F2F');
    txtNotes.setValue('');
  }
}

function navigatePoint(delta) {
  var newIdx = state.currentIndex + delta;
  if (newIdx >= 0 && newIdx < state.points.length) {
    state.currentIndex = newIdx;
    updateHighlight();
  }
}

function assignClass(className, classCode) {
  if (state.points.length === 0) return;
  var pt = state.points[state.currentIndex];
  var notes = txtNotes.getValue().trim();
  
  var prevClass = state.labels[pt.point_id] ? state.labels[pt.point_id].class : null;
  if (prevClass) {
    state.counts[prevClass]--;
  }
  
  state.labels[pt.point_id] = {
    point_id: pt.point_id,
    block_id: pt.block_id,
    lon: pt.lon,
    lat: pt.lat,
    class: className,
    class_code: classCode,
    notes: notes,
    timestamp: new Date().toISOString()
  };
  state.counts[className]++;
  
  updateStats();
  
  // In-panel milestone notification every 50 points (no alert popup)
  var totalDone = Object.keys(state.labels).length;
  if (totalDone > 0 && totalDone % 50 === 0 && !state.labels[pt.point_id]._milestoneSeen) {
    state.labels[pt.point_id]._milestoneSeen = true;
    lblMilestoneText.setValue('🔔 Milestone: ' + totalDone + ' points labeled! Please click "Save & Export Batch" below to persist.');
    pnlMilestone.style().set('shown', true);
  }
  
  advanceToNextUnlabeled();
}

function advanceToNextUnlabeled() {
  var found = false;
  for (var i = state.currentIndex + 1; i < state.points.length; i++) {
    if (!state.labels[state.points[i].point_id]) {
      state.currentIndex = i;
      found = true;
      break;
    }
  }
  if (!found) {
    for (var j = 0; j < state.currentIndex; j++) {
      if (!state.labels[state.points[j].point_id]) {
        state.currentIndex = j;
        found = true;
        break;
      }
    }
  }
  updateHighlight();
}

function updateStats() {
  var totalLabeled = Object.keys(state.labels).length;
  var totalPoints = state.points.length || 260;
  var pct = ((totalLabeled / totalPoints) * 100).toFixed(1);
  
  lblStatTotal.setValue('Labeled: ' + totalLabeled + ' / ' + totalPoints + ' (' + pct + '%)');
  lblStatSB.setValue('🍓 Strawberry: ' + state.counts.strawberry);
  lblStatOther.setValue('🥦 Other Crop: ' + state.counts.other_crop);
  lblStatNon.setValue('🏠 Non-Crop: ' + state.counts.non_crop);
  lblStatUnsure.setValue('❓ Unsure: ' + state.counts.unsure);
}

function exportLabelsToAsset() {
  var features = [];
  var ids = Object.keys(state.labels);
  if (ids.length === 0) {
    lblExportStatus.setValue('No labels to export yet.');
    return;
  }
  
  // Cumulative export containing all labeled points with explicit coordinates
  for (var i = 0; i < ids.length; i++) {
    var item = state.labels[ids[i]];
    var geom = ee.Geometry.Point([item.lon, item.lat]);
    features.push(ee.Feature(geom, {
      point_id: item.point_id,
      block_id: item.block_id,
      lon: item.lon,
      lat: item.lat,
      class: item.class,
      class_code: item.class_code,
      labeler_notes: item.notes,
      timestamp: item.timestamp
    }));
  }
  
  var outFc = ee.FeatureCollection(features);
  
  var batchStr = 'b' + pad(state.nextBatchNum, 2);
  var batchAssetId = LABELS_ASSET_PREFIX + '_' + batchStr;
  var desc = 'naip_labels_2022_' + batchStr + '_export';
  
  Export.table.toAsset({
    collection: outFc,
    description: desc,
    assetId: batchAssetId
  });
  
  lblExportStatus.setValue('Export task created for ' + batchStr + ' (' + ids.length + ' labels)! Open Tasks tab and click RUN.');
  pnlMilestone.style().set('shown', false);
  state.nextBatchNum++;
  btnExport.setLabel('💾 Save & Export Batch (next: b' + pad(state.nextBatchNum, 2) + ')');
}


// ===== SECTION 6: Multi-Batch Initialization & Resume Routine =====

function loadAuthoritativeBatch(callback) {
  // Correct JS signature: ee.data.listAssets(folder, params, callback)
  ee.data.listAssets(ASSET_FOLDER, {}, function(res, err) {
    if (err || !res || !res.assets) {
      print('Note: Folder list returned empty or fresh project folder.', err || '');
      callback();
      return;
    }
    
    var maxBatch = 0;
    var latestBatchAssetId = null;
    
    // Scan exclusively for numbered batches: naip_labels_2022_b(\d+)
    res.assets.forEach(function(asset) {
      var id = asset.id;
      var match = id.match(/naip_labels_2022_b(\d+)/);
      if (match) {
        var bNum = parseInt(match[1], 10);
        if (bNum > maxBatch) {
          maxBatch = bNum;
          latestBatchAssetId = id;
        }
      }
    });
    
    state.nextBatchNum = maxBatch + 1;
    btnExport.setLabel('💾 Save & Export Batch (next: b' + pad(state.nextBatchNum, 2) + ')');
    
    if (!latestBatchAssetId) {
      print('No existing numbered batches found. Starting fresh at batch b01.');
      callback();
      return;
    }
    
    print('Loading authoritative cumulative batch (b' + pad(maxBatch, 2) + '):', latestBatchAssetId);
    
    var authoritativeFc = ee.FeatureCollection(latestBatchAssetId);
    authoritativeFc.evaluate(function(batchJson, batchErr) {
      if (!batchErr && batchJson && batchJson.features) {
        batchJson.features.forEach(function(f) {
          var p = f.properties;
          if (p.point_id) {
            // Restore lon/lat with fallback to geometry coordinates
            var coords = (f.geometry && f.geometry.coordinates) ? f.geometry.coordinates : null;
            var lon = (p.lon !== undefined && p.lon !== null) ? p.lon : (coords ? coords[0] : null);
            var lat = (p.lat !== undefined && p.lat !== null) ? p.lat : (coords ? coords[1] : null);
            
            state.labels[p.point_id] = {
              point_id: p.point_id,
              block_id: p.block_id,
              lon: lon,
              lat: lat,
              class: p.class,
              class_code: p.class_code,
              notes: p.labeler_notes || '',
              timestamp: p.timestamp || ''
            };
            if (state.counts[p.class] !== undefined) {
              state.counts[p.class]++;
            }
          }
        });
        print('Resumed successfully: loaded ' + Object.keys(state.labels).length + ' labels from batch b' + pad(maxBatch, 2) + '.');
        updateStats();
      } else {
        print('Warning loading authoritative batch:', batchErr);
      }
      callback();
    });
  });
}

// Fetch candidates and trigger resume sequence
candidatesFc.evaluate(function(fcJson, err) {
  if (err || !fcJson || !fcJson.features) {
    lblProgress.setValue('Error loading candidate points!');
    print('Candidate loading error:', err);
    return;
  }
  
  var rawPoints = fcJson.features.map(function(f) {
    return {
      point_id: f.properties.point_id,
      block_id: f.properties.block_id,
      lon: f.properties.lon,
      lat: f.properties.lat
    };
  });
  
  // Seeded shuffle (seed 42) to eliminate stratum correlation with presentation order
  state.points = seededShuffle(rawPoints, 42);
  print('Loaded and shuffled ' + state.points.length + ' candidate points (seed 42).');
  
  loadAuthoritativeBatch(function() {
    advanceToNextUnlabeled();
  });
});
