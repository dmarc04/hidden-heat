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
 *   - The candidate asset contains ONLY: point_id, block_id, lon, lat.
 *   - Candidate points are rendered as small neutral markers.
 *   - Current active point is highlighted with automatic zoom (level ~18).
 *   - The labeler evaluates the 10 m pixel centered on the crosshair.
 * 
 * Multi-Batch Persistence & Resume:
 *   - Earth Engine refuses to overwrite existing asset IDs in Export tasks.
 *   - Therefore, exports are written to numbered batch assets:
 *       projects/dmarcenvs115c/assets/hidden_heat/naip_labels_2022_b01, b02, b03...
 *   - On startup, the script lists and merges all existing batch assets,
 *     populating previous labels, updating counters, and auto-resuming at the
 *     first unlabeled candidate point.
 *   - Auto-reminds to save/export every 50 labels.
 * 
 * How to run:
 *   1. Open https://code.earthengine.google.com/ in your browser.
 *   2. Create a new script, paste this entire file, and click 'Run'.
 *   3. Label points using the sidebar buttons [Strawberry], [Other Crop], [Non-Crop], [Unsure].
 *   4. Click 'Save & Export Labels' to trigger the Task in the Code Editor 'Tasks' tab.
 * =====================================================================
 */

// ===== SECTION 1: Configuration & Asset Definitions =====

var ASSET_FOLDER = 'projects/dmarcenvs115c/assets/hidden_heat';
var CANDIDATE_ASSET_ID = ASSET_FOLDER + '/m1_candidates_2022';
var LABELS_ASSET_PREFIX = ASSET_FOLDER + '/naip_labels_2022';

// Study area bounding box for NAIP filtering
var BBOX = ee.Geometry.BBox(-121.90, 36.55, -121.50, 37.00);

// Load NAIP 2022 Collection (all 57 DOQQs acquired May 2022)
var naip2022 = ee.ImageCollection('USDA/NAIP/DOQQ')
  .filterBounds(BBOX)
  .filterDate('2022-01-01', '2023-01-01');

var naipRgb = naip2022.select(['R', 'G', 'B']).mosaic();
var naipCir = naip2022.select(['N', 'R', 'G']).mosaic();

// Load pre-generated candidate points (blind: point_id, block_id, lon, lat only)
var candidatesFc = ee.FeatureCollection(CANDIDATE_ASSET_ID);

// Visualization palettes
var visRgb = {min: 0, max: 255};
var visCir = {min: 0, max: 255};


// ===== SECTION 2: Map Setup & Layers =====

Map.clear();
Map.setOptions('HYBRID');
Map.centerObject(BBOX, 11);

// Add base imagery layers
Map.addLayer(naipCir, visCir, 'NAIP 2022 False Color (CIR: N-R-G)', false);
Map.addLayer(naipRgb, visRgb, 'NAIP 2022 True Color (R-G-B)', true);

// Add candidate points as neutral small white circles
var candidatesVis = candidatesFc.style({
  color: 'FFFFFF',
  pointSize: 4,
  fillColor: 'FFFFFF88',
  width: 1
});
Map.addLayer(candidatesVis, {}, 'All Candidate Points (Neutral)', true);

// Create an empty image layer for highlighting the current target point
var highlightLayer = ui.Map.Layer(ee.Image().byte(), {palette: ['#FF0055', '#FFFF00']}, 'Current Target Point');
Map.layers().add(highlightLayer);


// ===== SECTION 3: Client-Side State Management =====

var state = {
  points: [],           // Array of {point_id, block_id, lon, lat}
  currentIndex: 0,      // Current index in points array
  labels: {},           // Map: point_id -> {class, class_code, notes, timestamp}
  counts: {
    strawberry: 0,
    other_crop: 0,
    non_crop: 0,
    unsure: 0
  },
  existingBatches: [],  // List of existing batch asset IDs merged on load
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

// Point Navigation Header
var lblProgress = ui.Label({
  value: 'Loading candidate points...',
  style: {fontSize: '15px', fontWeight: 'bold', color: '#1A237E', margin: '4px 0'}
});
sidebar.add(lblProgress);

var lblMeta = ui.Label({
  value: 'Block ID: - | Coords: -',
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

sidebar.add(makeClassButton('1. Strawberry (Plastic beds / berry canopy)', '#D32F2F', 'strawberry', 1));
sidebar.add(makeClassButton('2. Other Crop (Vegetables / vines / tree fruit)', '#388E3C', 'other_crop', 2));
sidebar.add(makeClassButton('3. Non-Crop (Urban / road / bare / natural veg)', '#1976D2', 'non_crop', 0));
sidebar.add(makeClassButton('4. Unsure (Mixed pixel / parcel edge / ambiguous)', '#757575', 'unsure', -1));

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

// Save & Export Button with Batch Sequence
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

function updateHighlight() {
  if (state.points.length === 0) return;
  var pt = state.points[state.currentIndex];
  var geom = ee.Geometry.Point([pt.lon, pt.lat]);
  
  // Highlight target point with an outer ring and center dot
  var ptImg = ee.Image().byte();
  var ring = geom.buffer(15).difference(geom.buffer(10));
  var dot = geom.buffer(4);
  var styled = ptImg.paint(ring, 1, 3).paint(dot, 2, 2);
  
  highlightLayer.setEeObject(styled);
  Map.centerObject(geom, 18);
  
  // Update Header
  lblProgress.setValue('Point ' + (state.currentIndex + 1) + ' of ' + state.points.length + ' (ID: ' + pt.point_id + ')');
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
  
  // Auto-reminder every 50 points
  var totalDone = Object.keys(state.labels).length;
  if (totalDone > 0 && totalDone % 50 === 0 && !state.labels[pt.point_id]._reminded) {
    state.labels[pt.point_id]._reminded = true;
    alert('Milestone: ' + totalDone + ' points labeled! Please click "Save & Export Batch to Asset" to persist your progress.');
  }
  
  // Advance to next unlabeled point automatically if available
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

function pad(num, size) {
  var s = '00' + num;
  return s.substr(s.length - size);
}

function exportLabelsToAsset() {
  var features = [];
  var ids = Object.keys(state.labels);
  if (ids.length === 0) {
    lblExportStatus.setValue('No labels to export yet.');
    return;
  }
  
  for (var i = 0; i < ids.length; i++) {
    var item = state.labels[ids[i]];
    var geom = ee.Geometry.Point([item.lon, item.lat]);
    features.push(ee.Feature(geom, {
      point_id: item.point_id,
      block_id: item.block_id,
      class: item.class,
      class_code: item.class_code,
      labeler_notes: item.notes,
      timestamp: item.timestamp
    }));
  }
  
  var outFc = ee.FeatureCollection(features);
  
  // Generate numbered batch asset name to prevent overwrite failure
  var batchStr = 'b' + pad(state.nextBatchNum, 2);
  var batchAssetId = LABELS_ASSET_PREFIX + '_' + batchStr;
  var desc = 'naip_labels_2022_' + batchStr + '_export';
  
  Export.table.toAsset({
    collection: outFc,
    description: desc,
    assetId: batchAssetId
  });
  
  lblExportStatus.setValue('Export task created for ' + batchStr + ' (' + ids.length + ' labels)! Open Tasks tab and click RUN.');
  state.nextBatchNum++;
  btnExport.setLabel('💾 Save & Export Batch (next: b' + pad(state.nextBatchNum, 2) + ')');
}


// ===== SECTION 6: Multi-Batch Initialization & Resume Routine =====

function mergeExistingBatches(callback) {
  // Query asset folder to locate all previous label batches
  ee.data.listAssets({parent: ASSET_FOLDER}, function(res, err) {
    if (err || !res || !res.assets) {
      print('Note: No previous batch assets found or cannot list folder.', err);
      callback();
      return;
    }
    
    var batchAssets = [];
    var maxBatch = 0;
    
    res.assets.forEach(function(asset) {
      var id = asset.id;
      // Match pattern naip_labels_2022_bXX or single naip_labels_2022
      var match = id.match(/naip_labels_2022_b(\d+)/);
      if (match) {
        batchAssets.push(id);
        var bNum = parseInt(match[1], 10);
        if (bNum > maxBatch) maxBatch = bNum;
      } else if (id.indexOf('naip_labels_2022') !== -1 && id.indexOf('candidates') === -1) {
        batchAssets.push(id);
      }
    });
    
    state.nextBatchNum = maxBatch + 1;
    btnExport.setLabel('💾 Save & Export Batch (next: b' + pad(state.nextBatchNum, 2) + ')');
    
    if (batchAssets.length === 0) {
      print('No existing label batches found. Starting fresh at batch b01.');
      callback();
      return;
    }
    
    print('Found ' + batchAssets.length + ' existing label batch(es):', batchAssets);
    
    // Merge all batch collections
    var merged = ee.FeatureCollection(batchAssets[0]);
    for (var k = 1; k < batchAssets.length; k++) {
      merged = merged.merge(ee.FeatureCollection(batchAssets[k]));
    }
    
    merged.evaluate(function(mergedJson, mergedErr) {
      if (!mergedErr && mergedJson && mergedJson.features) {
        mergedJson.features.forEach(function(f) {
          var p = f.properties;
          if (p.point_id && !state.labels[p.point_id]) {
            state.labels[p.point_id] = {
              point_id: p.point_id,
              block_id: p.block_id,
              lon: p.lon,
              lat: p.lat,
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
        print('Resumed: loaded ' + Object.keys(state.labels).length + ' previous unique labels across batches.');
        updateStats();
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
  
  state.points = fcJson.features.map(function(f) {
    return {
      point_id: f.properties.point_id,
      block_id: f.properties.block_id,
      lon: f.properties.lon,
      lat: f.properties.lat
    };
  });
  
  mergeExistingBatches(function() {
    advanceToNextUnlabeled();
  });
});
